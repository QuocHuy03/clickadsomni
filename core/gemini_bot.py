import google.generativeai as genai

class GeminiBot:
    def __init__(self, api_key=None):
        self.api_key = api_key
        if self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel('gemini-pro')
        else:
            self.model = None

    def set_api_key(self, api_key):
        self.api_key = api_key
        try:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel('gemini-pro')
        except:
            pass

    def analyze_content(self, post_text):
        """
        Analyze the post content to determine if we should comment.
        Returns a context/intent string or None if irrelevant.
        """
        if not self.model:
            return None
        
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

    def generate_reply(self, reason, context_text):
        if not self.model: return "Wow!"
        try:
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
