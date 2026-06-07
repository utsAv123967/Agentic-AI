import os
import requests
from urllib.parse import urlencode


class SAPService:
    def __init__(self):
        self.base_url = os.getenv("SAP_BASE_URL", "").strip('"').strip("'")
        self.api_key = os.getenv("SAP_API_KEY", "")

    def execute_get(self, endpoint_suffix: str) -> dict:
        """
        Executes an OData GET request against the SAP API.

        The endpoint_suffix can be:
          - A path like /A_EnterpriseProject(guid'xxx')
          - A path with query params like /A_EnterpriseProject?$top=50&$filter=...

        The APIKey header is always included for SAP sandbox auth.
        If no $format is specified, json is appended automatically.
        """
        url = f"{self.base_url}{endpoint_suffix}"

        # Ensure $format=json is always present
        if "$format=" not in url:
            separator = "&" if "?" in url else "?"
            url = f"{url}{separator}$format=json"

        headers = {}
        if self.api_key:
            headers["APIKey"] = self.api_key

        print(f"[SAP] GET {url}")

        try:
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            return response.json()

        except requests.exceptions.Timeout:
            print(f"[SAP] Timeout on {url}")
            return {"error": "SAP API request timed out. Try a more specific query with filters."}
        except requests.exceptions.RequestException as e:
            print(f"[SAP] Error: {e}")
            return {"error": f"Failed to fetch data from SAP API: {str(e)}"}
