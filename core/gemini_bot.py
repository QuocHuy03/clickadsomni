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

    def generate_reply(self, context, post_text):
        """
        Generate a reply based on the context.
        """
        if not self.model:
            return "Quan tâm ạ."

        prompt = f"""
        Context: {context}
        Original Post: "{post_text}"
        
        Write a short, natural, friendly Facebook comment (in Vietnamese) as a user.
        Do not sound like a bot. 
        If the context implies they need something, ask for a direct message (ib) or say we have it.
        Keep it under 20 words.
        """
        
        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except:
            return "Ib mình nhé!"
