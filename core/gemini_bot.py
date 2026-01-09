import google.generativeai as genai
import requests

class GeminiBot:
    def __init__(self, api_key=None):
        self.api_key = api_key
        if self.api_key:
            genai.configure(api_key=self.api_key)
            # Try gemini-2.5-flash first, then 1.5-flash, then fallback to pro
            try:
                self.model = genai.GenerativeModel('gemini-2.5-flash')
            except:
                try:
                    self.model = genai.GenerativeModel('gemini-1.5-flash')
                except:
                    # Fallback to gemini-pro if flash models not available
                    self.model = genai.GenerativeModel('gemini-pro')
        else:
            self.model = None

    def set_api_key(self, api_key):
        self.api_key = api_key
        try:
            genai.configure(api_key=self.api_key)
            # Try gemini-2.5-flash first, then 1.5-flash, then fallback to pro
            try:
                self.model = genai.GenerativeModel('gemini-2.5-flash')
            except:
                try:
                    self.model = genai.GenerativeModel('gemini-1.5-flash')
                except:
                    # Fallback to gemini-pro if flash models not available
                    self.model = genai.GenerativeModel('gemini-pro')
        except:
            pass
    
    def check_key_status(self):
        """
        Check if the API key is valid and active
        Returns: dict with 'status' ('live' or 'die') and 'message'
        """
        if not self.api_key:
            return {'status': 'die', 'message': 'No API key provided'}
        
        try:
            # Try gemini-2.5-flash first, fallback to 1.5-flash
            models_to_try = [
                "gemini-2.5-flash",
                "gemini-1.5-flash",
                "gemini-pro"
            ]
            
            payload = {
                "contents": [
                    {
                        "parts": [
                            {
                                "text": "How does AI work?"
                            }
                        ]
                    }
                ]
            }
            
            response = None
            last_error = None
            
            for model_name in models_to_try:
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
                    response = requests.post(
                        url,
                        json=payload,
                        headers={
                            "x-goog-api-key": self.api_key,
                            "Content-Type": "application/json"
                        },
                        timeout=30
                    )
                    # If we get a response (even error), break and process it
                    break
                except requests.exceptions.RequestException as e:
                    last_error = e
                    continue
            
            if response is None:
                return {'status': 'die', 'message': f'Failed to connect: {str(last_error)}'}
            
            if response.status_code == 200:
                data = response.json()
                if data and data.get('candidates') and len(data.get('candidates', [])) > 0:
                    return {'status': 'live', 'message': 'Key is active and responding'}
                return {'status': 'die', 'message': 'Key returned invalid response'}
            
            # Handle error responses
            if response.status_code == 401 or response.status_code == 403:
                return {'status': 'die', 'message': 'Key is invalid or expired'}
            
            if response.status_code == 429:
                return {'status': 'die', 'message': 'Key has exceeded rate limit'}
            
            error_data = response.json() if response.text else {}
            return {'status': 'die', 'message': error_data.get('error', {}).get('message', 'Key validation failed')}
            
        except requests.exceptions.Timeout:
            return {'status': 'die', 'message': 'Request timeout - key may be invalid'}
        except requests.exceptions.RequestException as e:
            return {'status': 'die', 'message': f'Network error: {str(e)}'}
        except Exception as e:
            return {'status': 'die', 'message': f'Unknown error: {str(e)}'}

    def analyze_content(self, post_text, custom_prompt=None):
        """
        Analyze the post content to determine if we should comment.
        Returns a context/intent string or None if irrelevant.
        """
        if not self.model:
            return None
        
        if custom_prompt:
            prompt = custom_prompt.replace("{post_text}", post_text)
        else:
            prompt = f"""
            Analyze this Facebook post content:
            "{post_text}"
            
            Determine if the author is a potential customer looking for products or services, 
            or if this is a discussion where I can introduce a product appropriately.
            If yes, summarize the need. If no (e.g., spam, irrelevant, news), return "IGNORE".
            Answer efficiently in 1 short sentence or "IGNORE".
            """
        
        try:
            response = self.model.generate_content(prompt)
            result = response.text.strip()
            if "IGNORE" in result.upper():
                return None
            return result
        except Exception as e:
            print(f"Gemini Error: {e}")
            return None

    def generate_reply(self, reason, context_text, custom_prompt=None):
        if not self.model: return "Wow!"
        try:
            if custom_prompt:
                prompt = custom_prompt.replace("{reason}", reason).replace("{context_text}", context_text)
            else:
                prompt = f"""
                You are a helpful Facebook community member.
                Context Post: "{context_text}"
                Reason to reply: {reason}
                
                Task: Write a short, natural, friendly, and engaging comment.
                IMPORTANT: Detect the language of the Context Post. If it is Vietnamese, reply in Vietnamese. If English, reply in English.
                Do not sound like a bot. Do not use hashtags. Keep it under 2 sentences.
                """
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except:
            return "Quan tâm! Ib mình nhé!"
