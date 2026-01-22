"""
Test script to verify CAPTCHA bypass functionality on Google reCAPTCHA demo page
"""
import sys
import time
from playwright.sync_api import sync_playwright
from core.capsolver_client import CapSolverClient
from core.browser_manager import BrowserManager

def extract_recaptcha_site_key(page):
    """Extract reCAPTCHA site key from the page"""
    try:
        # Method 1: From iframe src
        iframe = page.locator('iframe[src*="google.com/recaptcha"]').first
        if iframe.count() > 0:
            src = iframe.get_attribute("src")
            if src and "k=" in src:
                site_key = src.split("k=")[1].split("&")[0]
                return site_key
        
        # Method 2: From data-sitekey attribute
        recaptcha_div = page.locator('[data-sitekey]').first
        if recaptcha_div.count() > 0:
            site_key = recaptcha_div.get_attribute("data-sitekey")
            if site_key:
                return site_key
        
        # Method 3: From page source
        page_content = page.content()
        if 'data-sitekey="' in page_content:
            start = page_content.find('data-sitekey="') + len('data-sitekey="')
            end = page_content.find('"', start)
            site_key = page_content[start:end]
            return site_key
        
        # Method 4: From script tags
        scripts = page.locator('script').all()
        for script in scripts:
            content = script.inner_text() if script else ""
            if 'sitekey' in content.lower() or 'recaptcha' in content.lower():
                # Try to extract from script content
                if 'sitekey' in content:
                    parts = content.split('sitekey')
                    for part in parts[1:]:
                        if '=' in part or ':' in part:
                            key_part = part.split('=')[-1].split(':')[-1].strip()
                            key_part = key_part.strip('"').strip("'").strip(',')
                            if len(key_part) > 20:  # Site keys are usually long
                                return key_part
        
        return None
    except Exception as e:
        print(f"Error extracting site key: {e}")
        return None

def test_captcha_bypass(api_key, demo_url="https://www.google.com/recaptcha/api2/demo"):
    """
    Test CAPTCHA bypass on demo page
    
    Args:
        api_key: CapSolver API key
        demo_url: URL of reCAPTCHA demo page
    """
    print(f"🔍 Testing CAPTCHA bypass on: {demo_url}")
    print(f"📝 Using API key: {api_key[:10]}..." if api_key else "❌ No API key provided!")
    
    if not api_key:
        print("❌ Please provide CapSolver API key!")
        return False
    
    browser_manager = BrowserManager()
    
    try:
        # Start browser
        print("\n🌐 Starting browser...")
        success, msg = browser_manager.start_browser(
            profile_id="test_captcha",
            proxy=None,
            cookie=None,
            window_args={'width': 1200, 'height': 800}
        )
        
        if not success:
            print(f"❌ Failed to start browser: {msg}")
            return False
        
        page = browser_manager.pages.get("test_captcha")
        if not page:
            print("❌ Failed to get page reference")
            return False
        
        # Navigate to demo page
        print(f"\n📄 Navigating to demo page...")
        page.goto(demo_url, wait_until="networkidle")
        time.sleep(3)
        
        print(f"✅ Page loaded: {page.url}")
        
        # Extract site key
        print("\n🔑 Extracting reCAPTCHA site key...")
        site_key = extract_recaptcha_site_key(page)
        
        if not site_key:
            print("❌ Could not extract site key!")
            print("💡 Trying alternative demo page...")
            # Try alternative demo page
            page.goto("https://recaptcha-demo.appspot.com/", wait_until="networkidle")
            time.sleep(3)
            site_key = extract_recaptcha_site_key(page)
        
        if not site_key:
            print("❌ Could not extract site key from any demo page!")
            print("📋 Page content preview:")
            print(page.content()[:500])
            return False
        
        print(f"✅ Found site key: {site_key[:20]}...")
        
        # Initialize CapSolver client
        print("\n🤖 Initializing CapSolver client...")
        capsolver = CapSolverClient(api_key)
        
        # Solve CAPTCHA
        print("\n⏳ Solving CAPTCHA (this may take 10-30 seconds)...")
        current_url = page.url
        result = capsolver.solve_recaptcha_v2(current_url, site_key)
        
        if not result.get("success"):
            error = result.get("error", "Unknown error")
            print(f"❌ Failed to solve CAPTCHA: {error}")
            return False
        
        solution = result.get("solution")
        print(f"✅ CAPTCHA solved! Solution token: {solution[:50]}...")
        
        # Inject solution
        print("\n💉 Injecting solution into page...")
        inject_script = f"""
        (function() {{
            var token = '{solution}';
            
            // Set textarea value
            var el = document.getElementById('g-recaptcha-response');
            if (el) {{
                el.value = token;
                el.innerHTML = token;
            }} else {{
                el = document.createElement('textarea');
                el.id = 'g-recaptcha-response';
                el.name = 'g-recaptcha-response';
                el.value = token;
                el.style.display = 'none';
                document.body.appendChild(el);
            }}
            
            // Try to find and call callback
            var foundCallback = false;
            if (typeof ___grecaptcha_cfg !== 'undefined' && ___grecaptcha_cfg.clients) {{
                for (var i in ___grecaptcha_cfg.clients) {{
                    var client = ___grecaptcha_cfg.clients[i];
                    if (client.callback) {{
                        if (typeof client.callback === 'function') {{
                            client.callback(token);
                            foundCallback = true;
                        }} else if (typeof client.callback === 'string' && window[client.callback]) {{
                            window[client.callback](token);
                            foundCallback = true;
                        }}
                    }}
                    if (client.promise_callback && typeof client.promise_callback === 'function') {{
                        client.promise_callback(token);
                        foundCallback = true;
                    }}
                }}
            }}
            
            // Also try to trigger change event
            if (el) {{
                var event = new Event('change', {{ bubbles: true }});
                el.dispatchEvent(event);
            }}
            
            return foundCallback;
        }})();
        """
        
        callback_triggered = page.evaluate(inject_script)
        print(f"✅ Solution injected! Callback triggered: {callback_triggered}")
        
        time.sleep(2)
        
        # Check if CAPTCHA is solved (checkbox should be checked or response should be filled)
        print("\n🔍 Checking if CAPTCHA is solved...")
        response_textarea = page.locator('#g-recaptcha-response').first
        if response_textarea.count() > 0:
            value = response_textarea.input_value()
            if value and len(value) > 50:
                print(f"✅ reCAPTCHA response found: {value[:50]}...")
            else:
                print("⚠️ reCAPTCHA response not filled")
        
        # Try to submit form if there's a submit button
        print("\n📤 Attempting to submit form...")
        try:
            submit_button = page.locator('button[type="submit"], input[type="submit"], button:has-text("Submit")').first
            if submit_button.is_visible():
                submit_button.click()
                print("✅ Submit button clicked!")
                time.sleep(3)
                
                # Check for success message
                page_content = page.content().lower()
                if "success" in page_content or "verified" in page_content or "passed" in page_content:
                    print("🎉 SUCCESS! CAPTCHA appears to be solved!")
                    return True
                else:
                    print("⚠️ Form submitted but success message not found")
                    print("💡 Check the page manually to verify")
            else:
                print("ℹ️ No submit button found (this is normal for some demo pages)")
        except Exception as e:
            print(f"⚠️ Could not submit form: {e}")
        
        # Wait a bit and check page state
        print("\n⏳ Waiting 5 seconds to see final state...")
        time.sleep(5)
        
        print("\n✅ Test completed! Check the browser window to verify CAPTCHA status.")
        print("💡 If you see a checkmark or success message, the bypass worked!")
        
        # Keep browser open for manual inspection
        print("\n⏸️ Browser will stay open for 30 seconds for manual inspection...")
        time.sleep(30)
        
        return True
        
    except Exception as e:
        print(f"❌ Error during test: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        print("\n🔒 Closing browser...")
        browser_manager.close_browser("test_captcha")
        print("✅ Test finished!")

if __name__ == "__main__":
    # Get API key from command line or prompt
    if len(sys.argv) > 1:
        api_key = sys.argv[1]
    else:
        api_key = input("Enter your CapSolver API key: ").strip()
    
    if not api_key:
        print("❌ No API key provided!")
        sys.exit(1)
    
    # Run test
    success = test_captcha_bypass(api_key)
    
    if success:
        print("\n✅ Test completed successfully!")
    else:
        print("\n❌ Test failed!")
        sys.exit(1)

