    def perform_random_scrolls_and_clicks(self, page):
        """Perform random scrolls and clicks using Playwright page."""
        start_time = time.time()
        scroll_count = 0
        
        self.log(f"Starting browsing for {self.scroll_duration} seconds...")
        
        while self.is_running and (time.time() - start_time) < self.scroll_duration:
            # Calculate remaining time
            elapsed = time.time() - start_time
            remaining = self.scroll_duration - elapsed
            
            if remaining <= 0:
                break
            
            scroll_count += 1
            
            # Smooth Scroll using Playwright page.evaluate
            direction = random.choice(["up", "down", "down", "down"])
            if direction == "down":
                scroll_amount = random.randint(300, 700)
                steps = random.randint(15, 30)
                for i in range(steps):
                    if not self.is_running:
                        break
                    page.evaluate(f"window.scrollBy(0, {scroll_amount // steps})")
                    time.sleep(random.uniform(0.02, 0.05))
            else:
                scroll_amount = random.randint(200, 500)
                steps = random.randint(15, 30)
                for i in range(steps):
                    if not self.is_running:
                        break
                    page.evaluate(f"window.scrollBy(0, -{scroll_amount // steps})")
                    time.sleep(random.uniform(0.02, 0.05))
            
            # Check time again before sleep
            elapsed = time.time() - start_time
            remaining = self.scroll_duration - elapsed
            
            if remaining <= 0:
                break
            
            # Sleep between scrolls
            sleep_time = min(random.uniform(1, 3), remaining)
            self.interruptible_sleep(sleep_time)
            
            # Random Click on internal links
            if random.random() < 0.5:
                try:
                    # Get current hostname
                    current_host = page.evaluate("window.location.hostname")
                    
                    # Find all links
                    links = page.locator("a").all()
                    
                    clickable = []
                    for link in links:
                        try:
                            href = link.get_attribute("href")
                            if href and current_host in href and len(href) < 150:
                                if link.is_visible():
                                    clickable.append(link)
                        except:
                            pass
                    
                    if clickable:
                        target = random.choice(clickable)
                        
                        # Scroll to link
                        try:
                            target.scroll_into_view_if_needed()
                            self.interruptible_sleep(random.uniform(0.5, 1.5))
                        except:
                            pass
                        
                        href = target.get_attribute("href")
                        self.log(f"Clicking internal link: {href[:50] if href else 'unknown'}...")
                        
                        try:
                            target.click()
                        except:
                            # Fallback to JS click using locator's evaluate method
                            try:
                                target.evaluate("el => el.click()")
                            except:
                                # Last resort: try force click
                                target.click(force=True)
                        
                        # Wait after click
                        elapsed = time.time() - start_time
                        remaining = self.scroll_duration - elapsed
                        if remaining > 0:
                            sleep_time = min(random.uniform(2, 6), remaining)
                            self.interruptible_sleep(sleep_time)
                except Exception as e:
                    self.log(f"Click attempt failed: {e}")
                    pass
        
        total_time = time.time() - start_time
        self.log(f"Browsing completed: {scroll_count} scrolls in {total_time:.1f}s")
