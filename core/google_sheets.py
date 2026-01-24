"""
Google Sheets integration module - Simple GET only, no credentials needed
"""
import requests
import logging

logger = logging.getLogger(__name__)

class GoogleSheetsClient:
    def __init__(self):
        """Initialize Google Sheets client - no credentials needed for public sheets"""
        pass
    
    def get_sheet_data(self, sheet_id, worksheet_name=None, gid=0):
        """
        Get data from Google Sheet (public or shared)
        
        Args:
            sheet_id: Google Sheet ID (from the URL)
            worksheet_name: Name of the worksheet/tab or range (e.g., "KEY" or "KEY!A1:B100")
            gid: Worksheet GID (default: 0 for first sheet, ignored if worksheet_name provided)
        
        Returns:
            List of rows, where each row is a list of cell values
        """
        try:
            import csv
            from io import StringIO
            import urllib.parse
            
            # Parse worksheet name and range
            sheet_range = None
            if worksheet_name:
                # Check if it contains range notation (e.g., "KEY!A1:B100")
                if '!' in worksheet_name:
                    parts = worksheet_name.split('!')
                    worksheet_name = parts[0].strip()
                    if len(parts) > 1:
                        sheet_range = parts[1].strip()
                else:
                    # Just worksheet name, use all columns A and B
                    worksheet_name = worksheet_name.strip()
                    sheet_range = "A:B"  # Get all rows from columns A and B
            
            # Build URL with range if specified
            if worksheet_name and sheet_range:
                # Use range query with specific range
                url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet={urllib.parse.quote(worksheet_name)}&range={urllib.parse.quote(sheet_range)}"
            elif worksheet_name:
                # Just worksheet name, get all data from columns A and B
                url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet={urllib.parse.quote(worksheet_name)}&range=A:B"
            else:
                # Default: use CSV export for first sheet
                url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
            
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            # Parse CSV
            csv_data = response.text
            reader = csv.reader(StringIO(csv_data))
            all_values = list(reader)
            
            logger.info(f"Fetched {len(all_values)} rows from Google Sheet (worksheet: {worksheet_name or 'default'}, range: {sheet_range or 'all'})")
            return all_values
            
        except requests.exceptions.RequestException as e:
            raise Exception(f"Failed to fetch Google Sheet. Make sure the sheet is public or shared with 'Anyone with the link can view'. Error: {str(e)}")
        except Exception as e:
            logger.error(f"Error fetching Google Sheet data: {e}")
            raise
    
    def get_keyword_domain_pairs(self, sheet_id, worksheet_name=None, gid=0):
        """
        Get keyword and domain pairs from Google Sheet
        Assumes Column A = KEYWORD, Column B = DOMAIN
        
        Args:
            sheet_id: Google Sheet ID
            worksheet_name: Name of the worksheet/tab (optional)
            gid: Worksheet GID (default: 0 for first sheet)
        
        Returns:
            List of tuples: [(keyword, domain), ...]
        """
        try:
            rows = self.get_sheet_data(sheet_id, worksheet_name, gid)
            
            pairs = []
            for i, row in enumerate(rows):
                # Skip empty rows
                if not row or len(row) < 2:
                    continue
                
                keyword = row[0].strip() if len(row) > 0 and row[0] else ""
                domain = row[1].strip() if len(row) > 1 and row[1] else ""
                
                # Skip header row if it looks like a header
                if i == 0:
                    keyword_upper = keyword.upper()
                    if "KEYWORD" in keyword_upper or "KEY" in keyword_upper or "DOMAIN" in keyword_upper or "URL" in keyword_upper:
                        continue  # Skip header row
                
                # Skip if both are empty
                if not keyword and not domain:
                    continue
                
                # Skip if keyword or domain is empty (both should have values for valid entry)
                if not keyword or not domain:
                    continue
                
                # Ensure domain has http:// or https://
                if domain and not domain.startswith(('http://', 'https://')):
                    domain = 'https://' + domain
                
                pairs.append((keyword, domain))
            
            logger.info(f"Extracted {len(pairs)} keyword-domain pairs from Google Sheet")
            return pairs
            
        except Exception as e:
            logger.error(f"Error getting keyword-domain pairs: {e}")
            raise

