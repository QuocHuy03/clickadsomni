"""
CapSolver API Client for solving reCAPTCHA v2
Documentation: https://docs.capsolver.com/en/api/
"""

import requests
import time


class CapSolverClient:
    """Client to interact with CapSolver API for solving reCAPTCHA v2"""
    
    def __init__(self, api_key):
        """
        Initialize CapSolver client
        
        Args:
            api_key (str): CapSolver API key
        """
        self.api_key = api_key
        self.base_url = "https://api.capsolver.com"
    
    def create_task(self, website_url, website_key):
        """
        Create a reCAPTCHA v2 solving task
        
        Args:
            website_url (str): The URL where the reCAPTCHA is located
            website_key (str): The reCAPTCHA site key
            
        Returns:
            dict: API response containing task_id if successful
        """
        payload = {
            "clientKey": self.api_key,
            "task": {
                "type": "ReCaptchaV2TaskProxyless",
                "websiteURL": website_url,
                "websiteKey": website_key
            }
        }
        
        try:
            response = requests.post(
                f"{self.base_url}/createTask",
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            result = response.json()
            
            if result.get("errorId") == 0:
                return {"success": True, "task_id": result.get("taskId")}
            else:
                return {
                    "success": False,
                    "error": result.get("errorDescription", "Unknown error")
                }
        except requests.exceptions.RequestException as e:
            return {"success": False, "error": f"Request failed: {str(e)}"}
    
    def get_task_result(self, task_id, max_wait=120):
        """
        Get the result of a solving task (with polling)
        
        Args:
            task_id (str): The task ID returned from create_task
            max_wait (int): Maximum time to wait in seconds
            
        Returns:
            dict: API response containing solution if successful
        """
        payload = {
            "clientKey": self.api_key,
            "taskId": task_id
        }
        
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            try:
                response = requests.post(
                    f"{self.base_url}/getTaskResult",
                    json=payload,
                    timeout=30
                )
                response.raise_for_status()
                result = response.json()
                
                if result.get("errorId") == 0:
                    status = result.get("status")
                    
                    if status == "ready":
                        # Task completed successfully
                        solution = result.get("solution", {})
                        return {
                            "success": True,
                            "solution": solution.get("gRecaptchaResponse")
                        }
                    elif status == "processing":
                        # Still processing, wait and retry
                        time.sleep(3)
                        continue
                    else:
                        return {"success": False, "error": f"Unknown status: {status}"}
                else:
                    return {
                        "success": False,
                        "error": result.get("errorDescription", "Unknown error")
                    }
            except requests.exceptions.RequestException as e:
                return {"success": False, "error": f"Request failed: {str(e)}"}
        
        return {"success": False, "error": "Timeout waiting for solution"}
    
    def solve_recaptcha_v2(self, website_url, website_key):
        """
        High-level method to solve reCAPTCHA v2
        
        Args:
            website_url (str): The URL where the reCAPTCHA is located
            website_key (str): The reCAPTCHA site key
            
        Returns:
            dict: Contains 'success' (bool) and 'solution' (str) or 'error' (str)
        """
        # Step 1: Create task
        create_result = self.create_task(website_url, website_key)
        
        if not create_result.get("success"):
            return create_result
        
        task_id = create_result.get("task_id")
        
        # Step 2: Get result
        return self.get_task_result(task_id)
