import socket
import threading
import select
import base64
import time

class ProxyBridge:
    def __init__(self, proxy_str):
        self.proxy_str = proxy_str
        self.host = "127.0.0.1"
        self.port = 0 # Random free port
        self.server_socket = None
        self.running = False
        self.thread = None
        self.upstream_config = self._parse_proxy(proxy_str)

    def _parse_proxy(self, proxy_str):
        try:
            parts = proxy_str.split(':')
            if len(parts) == 4:
                return {
                    "host": parts[0],
                    "port": int(parts[1]),
                    "user": parts[2],
                    "pass": parts[3]
                }
        except:
            pass
        return None

    def start(self):
        if not self.upstream_config:
            print("Invalid proxy configuration for bridge.")
            return False

        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.bind((self.host, 0))
            self.port = self.server_socket.getsockname()[1]
            self.server_socket.listen(10)
            self.running = True
            
            self.thread = threading.Thread(target=self._accept_loop, daemon=True)
            self.thread.start()
            # print(f"Proxy Bridge started on {self.host}:{self.port} -> {self.upstream_config['host']}")
            return True
        except Exception as e:
            print(f"Failed to start Proxy Bridge: {e}")
            return False

    def stop(self):
        self.running = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass

    def _accept_loop(self):
        while self.running:
            try:
                ready, _, _ = select.select([self.server_socket], [], [], 1.0)
                if ready:
                    client_socket, addr = self.server_socket.accept()
                    client_thread = threading.Thread(target=self._handle_client, args=(client_socket,), daemon=True)
                    client_thread.start()
            except:
                pass

    def _handle_client(self, client_socket):
        upstream_socket = None
        try:
            # 1. Read the CONNECT request from Chrome
            request = b''
            client_socket.setblocking(0)
            while True:
                ready, _, _ = select.select([client_socket], [], [], 0.5)
                if not ready: break
                chunk = client_socket.recv(4096)
                if not chunk: break
                request += chunk
                if b'\r\n\r\n' in request: break
            
            if not request:
                client_socket.close()
                return

            # Keep it simple: We basically only care about CONNECT for HTTPS tunneling
            # Chrome uses CONNECT for everything when a proxy server is set for https/http
            
            first_line = request.split(b'\n')[0].decode('utf-8', errors='ignore')
            if 'CONNECT' not in first_line:
                # Handle non-CONNECT (http) if needed, but for now just close as we target FB (https)
                client_socket.close()
                return

            # Parse target
            # CONNECT www.facebook.com:443 HTTP/1.1
            target = first_line.split(' ')[1]
            # print(f"Bridge Request: {target}")

            # 2. Connect to Upstream Proxy
            upstream_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            upstream_socket.settimeout(10)
            upstream_socket.connect((self.upstream_config['host'], self.upstream_config['port']))

            # 3. Construct Auth Header
            auth_str = f"{self.upstream_config['user']}:{self.upstream_config['pass']}"
            auth_b64 = base64.b64encode(auth_str.encode()).decode()
            
            # 4. Send CONNECT to Upstream with Auth
            # We rewrite the request to the upstream proxy
            upstream_connect = f"CONNECT {target} HTTP/1.1\r\n" \
                               f"Host: {target}\r\n" \
                               f"Proxy-Authorization: Basic {auth_b64}\r\n" \
                               f"Proxy-Connection: Keep-Alive\r\n\r\n"
            
            upstream_socket.sendall(upstream_connect.encode())

            # 5. Read Upstream Response
            response = b''
            while True:
                chunk = upstream_socket.recv(4096)
                if not chunk: break
                response += chunk
                if b'\r\n\r\n' in response: break
            
            # Check for 200 OK
            if b'200 Connection established' in response or b'200 OK' in response:
                # 6. Send 200 OK to Client
                client_socket.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                
                # 7. Pipe data
                self._pipe_sockets(client_socket, upstream_socket)
            else:
                # print(f"Upstream denied: {response[:100]}")
                client_socket.close()
                upstream_socket.close()

        except Exception as e:
            # print(f"Bridge Error: {e}")
            if client_socket: client_socket.close()
            if upstream_socket: upstream_socket.close()

    def _pipe_sockets(self, sock1, sock2):
        sockets = [sock1, sock2]
        sock1.settimeout(None)
        sock2.settimeout(None)
        sock1.setblocking(1)
        sock2.setblocking(1)
        
        try:
            while self.running:
                # Wait for data or error
                r, _, x = select.select(sockets, [], sockets, 10.0)
                if x: break
                if not r: continue # Timeout, keep alive

                for s in r:
                    data = s.recv(16384)
                    if not data: return # Closed
                    
                    if s is sock1:
                        sock2.sendall(data)
                    else:
                        sock1.sendall(data)
        except:
            pass
        finally:
            try: sock1.close()
            except: pass
            try: sock2.close()
            except: pass
