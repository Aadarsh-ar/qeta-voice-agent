import os
import httpx
import logging
import asyncio
import uuid
from typing import Dict, Any, List, Optional

logger = logging.getLogger("telephony-provider")

class TelephonyConfigurationError(Exception):
    pass

class TelephonyProvider:
    async def search_numbers(
        self,
        country: str = "US",
        area_code: Optional[str] = None,
        number_type: str = "local",
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        raise NotImplementedError()

    async def get_number(self, phone_number_id: str) -> Dict[str, Any]:
        raise NotImplementedError()

    async def provision_number(
        self,
        phone_number: str,
        country: str = "US",
        organization_id: str = ""
    ) -> Dict[str, Any]:
        raise NotImplementedError()

    async def release_number(self, provider_number_id: str) -> bool:
        raise NotImplementedError()

    async def configure_webhook(self, provider_number_id: str, webhook_url: str) -> bool:
        raise NotImplementedError()

    async def configure_voice_route(self, provider_number_id: str, sip_trunk_id: str) -> bool:
        raise NotImplementedError()

    async def make_call(self, from_number: str, to_number: str, sip_uri: str) -> Dict[str, Any]:
        raise NotImplementedError()

    async def hangup_call(self, call_id: str) -> bool:
        raise NotImplementedError()

    async def get_call_status(self, call_id: str) -> Dict[str, Any]:
        raise NotImplementedError()

    async def get_call_usage(self, call_id: str) -> Dict[str, Any]:
        raise NotImplementedError()

    async def get_number_capabilities(self, phone_number: str) -> Dict[str, Any]:
        raise NotImplementedError()


class VobizTelephonyProvider(TelephonyProvider):
    def __init__(self, auth_id: str, auth_token: str, sandbox_mode: bool = False):
        self.auth_id = auth_id
        self.auth_token = auth_token
        self.api_base_url = "https://api.vobiz.ai/api/v1"
        self._use_sandbox = sandbox_mode
        self.headers = {
            "X-Auth-Id": self.auth_id,
            "X-Auth-Token": self.auth_token,
            "Content-Type": "application/json"
        }
        logger.info(f"VobizTelephonyProvider initialized. sandbox_mode={self._use_sandbox}")


    def _is_sandbox(self) -> bool:
        return self._use_sandbox

    async def search_numbers(
        self,
        country: str = "US",
        area_code: Optional[str] = None,
        number_type: str = "local",
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 25
    ) -> Dict[str, Any]:
        """
        Browse Vobiz phone numbers in inventory.
        In sandbox, generates a deterministic, paginated mock inventory.
        """
        if self._is_sandbox():
            results = []
            if country.upper() == "IN":
                cities_map = [
                    {"area_code": "40", "city": "Hyderabad", "region": "Telangana"},
                    {"area_code": "80", "city": "Bangalore", "region": "Karnataka"},
                    {"area_code": "44", "city": "Chennai", "region": "Tamil Nadu"},
                    {"area_code": "22", "city": "Mumbai", "region": "Maharashtra"},
                    {"area_code": "11", "city": "New Delhi", "region": "Delhi"}
                ]
                for i in range(120):
                    city_info = cities_map[i % len(cities_map)]
                    num_type = "tollFree" if (i % 7 == 0) else "local"
                    suffix = str(1000000 + i * 137)[1:]
                    phone = f"+91{city_info['area_code']}{suffix}"
                    results.append({
                        "id": phone,
                        "phone_number": phone,
                        "country": "IN",
                        "region": city_info["region"],
                        "city": city_info["city"],
                        "area_code": city_info["area_code"],
                        "number_type": num_type,
                        "voice_enabled": True,
                        "sms_enabled": (i % 3 == 0),
                        "inbound_enabled": True,
                        "outbound_enabled": True,
                        "monthly_price": 1299.00 if num_type == "tollFree" else 799.00,
                        "currency": "INR",
                        "availability": "available"
                    })
            else:
                for i in range(120):
                    num_type = "tollFree" if (i % 8 == 0) else "local"
                    area = "800" if num_type == "tollFree" else ("415" if (i % 2 == 0) else "212")
                    city = "Toll-Free" if num_type == "tollFree" else ("San Francisco" if area == "415" else "New York")
                    region = "US" if num_type == "tollFree" else ("CA" if area == "415" else "NY")
                    suffix = str(5550000 + i * 47)[1:]
                    phone = f"+1{area}{suffix}"
                    results.append({
                        "id": phone,
                        "phone_number": phone,
                        "country": country.upper(),
                        "region": region,
                        "city": city,
                        "area_code": area,
                        "number_type": num_type,
                        "voice_enabled": True,
                        "sms_enabled": True,
                        "inbound_enabled": True,
                        "outbound_enabled": True,
                        "monthly_price": 4.00 if num_type == "tollFree" else 2.00,
                        "currency": "USD",
                        "availability": "available"
                    })

            # Apply filtering
            if area_code:
                results = [r for r in results if r["area_code"] == area_code]
            if number_type:
                results = [r for r in results if r["number_type"] == number_type]
            if search:
                results = [r for r in results if search in r["phone_number"]]

            # Sort deterministically
            results.sort(key=lambda x: x["phone_number"])

            total = len(results)
            start = (page - 1) * page_size
            end = start + page_size
            paginated_items = results[start:end]

            return {
                "items": paginated_items,
                "page": page,
                "per_page": page_size,
                "total": total
            }

        # Real Vobiz API inventory call
        url = f"{self.api_base_url}/Account/{self.auth_id}/inventory/numbers"
        params = {
            "country": country,
            "page": page,
            "per_page": page_size
        }
        if search:
            params["search"] = search
        elif area_code:
            # If search is not explicitly set but area_code is, match prefix
            # E.g. area_code "40" matches +9140...
            params["search"] = area_code

        async with httpx.AsyncClient() as client:
            try:
                res = await client.get(url, headers=self.headers, params=params, timeout=10.0)
                if res.status_code != 200:
                    logger.error(f"Vobiz API inventory error: {res.text}")
                    raise Exception(f"Vobiz API Error: {res.text}")
                
                data = res.json()
                items = []
                for n in data.get("items", []):
                    # Guess/parse area code from E.164 (e.g. Hyderabad +9140 -> 40)
                    e164 = n["e164"]
                    n_area = area_code or (e164[3:5] if country.upper() == "IN" else e164[2:5])
                    
                    # Deduce number type
                    n_type = "tollFree" if "800" in e164 or "1800" in e164 else number_type
                    
                    capabilities = n.get("capabilities", ["voice"])
                    items.append({
                        "id": e164,
                        "phone_number": e164,
                        "country": n.get("country", country),
                        "region": n.get("region"),
                        "city": None,
                        "area_code": n_area,
                        "number_type": n_type,
                        "voice_enabled": "voice" in capabilities,
                        "sms_enabled": "sms" in capabilities,
                        "inbound_enabled": True,
                        "outbound_enabled": True,
                        "monthly_price": n.get("monthly_fee", 0.0), # Will be enriched with Qeta pricing
                        "currency": n.get("currency", "INR"),
                        "availability": "available"
                    })
                
                return {
                    "items": items,
                    "page": data.get("page", page),
                    "per_page": data.get("per_page", page_size),
                    "total": data.get("total", len(items))
                }
            except httpx.RequestError as e:
                logger.error(f"Vobiz connection failed: {e}")
                raise Exception(f"Failed to connect to Vobiz: {e}")

    async def get_number(self, phone_number_id: str) -> Dict[str, Any]:
        if self._is_sandbox():
            return {
                "id": phone_number_id,
                "phone_number": phone_number_id,
                "status": "active",
                "provider": "vobiz"
            }

        url = f"{self.api_base_url}/Account/{self.auth_id}/numbers/{phone_number_id}"
        async with httpx.AsyncClient() as client:
            try:
                res = await client.get(url, headers=self.headers, timeout=10.0)
                if res.status_code == 404:
                    return {"id": phone_number_id, "status": "released"}
                if res.status_code != 200:
                    raise Exception(f"Vobiz API Error: {res.text}")
                return res.json()
            except Exception as e:
                logger.error(f"Vobiz get_number error: {e}")
                return {"id": phone_number_id, "status": "unknown"}

    async def provision_number(
        self,
        phone_number: str,
        country: str = "US",
        organization_id: str = ""
    ) -> Dict[str, Any]:
        """
        Purchase a phone number from inventory.
        """
        if self._is_sandbox():
            return {
                "provider_number_id": f"VBZ-{uuid.uuid4().hex[:8]}",
                "phone_number": phone_number,
                "friendly_name": f"Qeta - {phone_number}",
                "voice_enabled": True,
                "sms_enabled": True,
                "provider": "vobiz"
            }

        url = f"{self.api_base_url}/Account/{self.auth_id}/numbers/purchase-from-inventory"
        json_data = {
            "e164": phone_number,
            "currency": "INR" if country.upper() == "IN" else "USD"
        }
        async with httpx.AsyncClient() as client:
            try:
                res = await client.post(url, headers=self.headers, json=json_data, timeout=15.0)
                if res.status_code not in (200, 201):
                    logger.error(f"Vobiz purchase error: {res.text}")
                    raise Exception(f"Vobiz Purchase Failed: {res.text}")
                
                info = res.json()
                return {
                    "provider_number_id": info.get("e164") or phone_number,
                    "phone_number": info.get("e164") or phone_number,
                    "friendly_name": f"Qeta - {phone_number}",
                    "voice_enabled": "voice" in info.get("capabilities", ["voice"]),
                    "sms_enabled": "sms" in info.get("capabilities", []),
                    "provider": "vobiz"
                }
            except httpx.RequestError as e:
                logger.error(f"Vobiz connection failed: {e}")
                raise Exception(f"Failed to connect to Vobiz: {e}")

    async def release_number(self, provider_number_id: str) -> bool:
        if self._is_sandbox():
            return True

        # URL-encode the phone number/id as required by Vobiz API path parameter (e.g. +9198... becomes %2B9198...)
        import urllib.parse
        encoded_id = urllib.parse.quote(provider_number_id)
        url = f"{self.api_base_url}/Account/{self.auth_id}/numbers/{encoded_id}"
        async with httpx.AsyncClient() as client:
            try:
                res = await client.delete(url, headers=self.headers, timeout=10.0)
                return res.status_code in (200, 204)
            except Exception as e:
                logger.error(f"Vobiz release failed: {e}")
                return False

    async def create_vobiz_sub_account(self, org_name: str, email: str, business_type: str = "private_limited") -> Dict[str, Any]:
        """
        Creates a dedicated customer_use sub-account under the main parent account.
        """
        if self._is_sandbox():
            mock_sub_id = f"SA_MOCK{uuid.uuid4().hex[:6]}"
            return {
                "auth_id": mock_sub_id,
                "auth_token": f"token_{uuid.uuid4().hex[:12]}",
                "sub_account": {"id": mock_sub_id, "name": org_name}
            }

        url = f"{self.api_base_url}/accounts/{self.auth_id}/sub-accounts/"
        body = {
            "name": org_name,
            "email": email,
            "kyc_mode": "customer_use",
            "business_type": business_type,
            "enabled": True
        }
        async with httpx.AsyncClient() as client:
            try:
                res = await client.post(url, headers=self.headers, json=body, timeout=15.0)
                if res.status_code not in (200, 201):
                    logger.error(f"Failed to create Vobiz sub-account: {res.text}")
                    raise Exception(f"Vobiz Sub-Account Creation Failed: {res.text}")
                return res.json()
            except Exception as e:
                logger.error(f"Vobiz sub-account exception: {e}")
                raise

    async def create_kyc_session(self, sub_auth_id: str, redirect_url: str, webhook_url: str) -> Dict[str, Any]:
        """
        Initiates a Vobiz-hosted KYC redirect session for the sub-account.
        """
        if self._is_sandbox():
            # In sandbox mode, use test endpoints or return a mock widget url
            return {
                "session_id": f"sess_{uuid.uuid4().hex[:8]}",
                "widget_url": f"https://kyc.vobiz.ai/verify?token=kst_mock_{uuid.uuid4().hex[:8]}&sub_auth_id={sub_auth_id}&redirect_url={redirect_url}"
            }

        url = f"{self.api_base_url}/sub-accounts/{sub_auth_id}/kyc-sessions"
        body = {
            "account_auth_id": sub_auth_id,
            "flow_type": "redirect",
            "redirect_url": redirect_url,
            "webhook_url": webhook_url,
            "expires_in_days": 7
        }
        async with httpx.AsyncClient() as client:
            try:
                res = await client.post(url, headers=self.headers, json=body, timeout=15.0)
                if res.status_code not in (200, 201):
                    logger.error(f"Failed to create Vobiz KYC session: {res.text}")
                    raise Exception(f"Vobiz KYC Session Creation Failed: {res.text}")
                return res.json()
            except Exception as e:
                logger.error(f"Vobiz KYC session exception: {e}")
                raise

    async def get_sub_account_kyc_status(self, sub_auth_id: str) -> Dict[str, Any]:
        """
        Fetches the aggregated sub-account KYC status.
        """
        if self._is_sandbox():
            # Sandbox default
            return {
                "overall_status": "verified",
                "kyc_calls_blocked": False,
                "verifications": {}
            }

        url = f"{self.api_base_url}/sub-accounts/{sub_auth_id}/kyc/status"
        async with httpx.AsyncClient() as client:
            try:
                res = await client.get(url, headers=self.headers, timeout=10.0)
                if res.status_code != 200:
                    logger.error(f"Failed to get sub-account KYC status: {res.text}")
                    raise Exception(f"Vobiz KYC Status Failed: {res.text}")
                return res.json()
            except Exception as e:
                logger.error(f"Vobiz KYC status exception: {e}")
                raise

    async def configure_webhook(self, provider_number_id: str, webhook_url: str) -> bool:
        if self._is_sandbox():
            return True

        url = f"{self.api_base_url}/numbers/{provider_number_id}/webhook"
        json_data = {"webhook_url": webhook_url}
        async with httpx.AsyncClient() as client:
            try:
                res = await client.post(url, headers=self.headers, json=json_data, timeout=10.0)
                return res.status_code == 200
            except Exception as e:
                logger.error(f"Vobiz webhook configuration failed: {e}")
                return False

    async def configure_voice_route(self, provider_number_id: str, sip_trunk_id: str) -> bool:
        if self._is_sandbox():
            return True

        url = f"{self.api_base_url}/numbers/{provider_number_id}/route"
        json_data = {"sip_trunk_id": sip_trunk_id}
        async with httpx.AsyncClient() as client:
            try:
                res = await client.post(url, headers=self.headers, json=json_data, timeout=10.0)
                return res.status_code == 200
            except Exception as e:
                logger.error(f"Vobiz voice route configuration failed: {e}")
                return False

    async def make_call(self, from_number: str, to_number: str, sip_uri: str) -> Dict[str, Any]:
        if self._is_sandbox():
            return {"call_id": f"VBZ-CALL-{uuid.uuid4().hex[:6]}", "status": "ringing"}

        url = f"{self.api_base_url}/calls/create"
        json_data = {
            "from": from_number,
            "to": to_number,
            "sip_uri": sip_uri
        }
        async with httpx.AsyncClient() as client:
            try:
                res = await client.post(url, headers=self.headers, json=json_data, timeout=10.0)
                if res.status_code not in (200, 201):
                    raise Exception(f"Vobiz make_call failed: {res.text}")
                return res.json()
            except Exception as e:
                logger.error(f"Vobiz make_call exception: {e}")
                raise

    async def hangup_call(self, call_id: str) -> bool:
        if self._is_sandbox():
            return True

        url = f"{self.api_base_url}/calls/{call_id}/hangup"
        async with httpx.AsyncClient() as client:
            try:
                res = await client.post(url, headers=self.headers, timeout=10.0)
                return res.status_code == 200
            except Exception as e:
                logger.error(f"Vobiz hangup failed: {e}")
                return False

    async def get_call_status(self, call_id: str) -> Dict[str, Any]:
        if self._is_sandbox():
            return {"call_id": call_id, "status": "completed"}

        url = f"{self.api_base_url}/calls/{call_id}/status"
        async with httpx.AsyncClient() as client:
            try:
                res = await client.get(url, headers=self.headers, timeout=10.0)
                return res.json()
            except Exception as e:
                logger.error(f"Vobiz get_call_status failed: {e}")
                return {"call_id": call_id, "status": "unknown"}

    async def get_call_usage(self, call_id: str) -> Dict[str, Any]:
        if self._is_sandbox():
            return {"call_id": call_id, "duration": 120, "cost": 0.03}

        url = f"{self.api_base_url}/calls/{call_id}/usage"
        async with httpx.AsyncClient() as client:
            try:
                res = await client.get(url, headers=self.headers, timeout=10.0)
                return res.json()
            except Exception as e:
                logger.error(f"Vobiz get_call_usage failed: {e}")
                return {"call_id": call_id, "duration": 0, "cost": 0.0}

    async def get_number_capabilities(self, phone_number: str) -> Dict[str, Any]:
        if self._is_sandbox():
            return {"voice": True, "sms": True}

        url = f"{self.api_base_url}/numbers/capabilities"
        async with httpx.AsyncClient() as client:
            try:
                res = await client.get(url, headers=self.headers, params={"phone_number": phone_number}, timeout=10.0)
                return res.json()
            except Exception as e:
                logger.error(f"Vobiz get_number_capabilities failed: {e}")
                return {"voice": True, "sms": True}


class TwilioProvider(TelephonyProvider):
    def __init__(self):
        self.account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        self.auth_token = os.getenv("TWILIO_AUTH_TOKEN")
        if not self.account_sid or not self.auth_token:
            raise TelephonyConfigurationError(
                "Real telephony provider credentials are required to provision real numbers. "
                "Please configure TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN."
            )
        self.auth = (self.account_sid, self.auth_token)

    async def search_numbers(
        self,
        country: str = "US",
        area_code: Optional[str] = None,
        number_type: str = "local",
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        sub_type = "Local" if number_type.lower() == "local" else "TollFree"
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/AvailablePhoneNumbers/{country}/{sub_type}.json"
        params = {"PageSize": str(limit)}
        if area_code:
            params["AreaCode"] = area_code

        async with httpx.AsyncClient() as client:
            try:
                res = await client.get(url, auth=self.auth, params=params, timeout=10.0)
                if res.status_code != 200:
                    raise Exception(f"Twilio API Error: {res.text}")
                data = res.json()
                results = []
                for n in data.get("available_phone_numbers", []):
                    results.append({
                        "phone_number": n["phone_number"],
                        "country": country,
                        "area_code": area_code or n["phone_number"][2:5],
                        "number_type": number_type,
                        "voice": n.get("capabilities", {}).get("voice", True),
                        "sms": n.get("capabilities", {}).get("SMS", True),
                        "provider": "twilio"
                    })
                return results
            except Exception as e:
                logger.error(f"Twilio search connection failed: {e}")
                raise

    async def get_number(self, phone_number_id: str) -> Dict[str, Any]:
        return {"id": phone_number_id, "status": "active", "provider": "twilio"}

    async def provision_number(self, phone_number: str, country: str = "US", organization_id: str = "") -> Dict[str, Any]:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/IncomingPhoneNumbers.json"
        data = {"PhoneNumber": phone_number, "FriendlyName": f"Qeta - {organization_id[:8]}"}
        async with httpx.AsyncClient() as client:
            res = await client.post(url, auth=self.auth, data=data, timeout=10.0)
            if res.status_code not in (200, 201):
                raise Exception(f"Twilio purchase failed: {res.text}")
            info = res.json()
            return {
                "provider_number_id": info["sid"],
                "phone_number": info["phone_number"],
                "friendly_name": info.get("friendly_name"),
                "voice_enabled": True,
                "sms_enabled": True,
                "provider": "twilio"
            }

    async def release_number(self, provider_number_id: str) -> bool:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/IncomingPhoneNumbers/{provider_number_id}.json"
        async with httpx.AsyncClient() as client:
            res = await client.delete(url, auth=self.auth, timeout=10.0)
            return res.status_code in (200, 204)

    async def configure_webhook(self, provider_number_id: str, webhook_url: str) -> bool:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/IncomingPhoneNumbers/{provider_number_id}.json"
        data = {"VoiceUrl": webhook_url, "VoiceMethod": "POST"}
        async with httpx.AsyncClient() as client:
            res = await client.post(url, auth=self.auth, data=data, timeout=10.0)
            return res.status_code == 200

    async def configure_voice_route(self, provider_number_id: str, sip_trunk_id: str) -> bool:
        return True

    async def make_call(self, from_number: str, to_number: str, sip_uri: str) -> Dict[str, Any]:
        return {"call_id": f"TWILIO-CALL-{uuid.uuid4().hex[:6]}", "status": "ringing"}

    async def hangup_call(self, call_id: str) -> bool:
        return True

    async def get_call_status(self, call_id: str) -> Dict[str, Any]:
        return {"status": "completed"}

    async def get_call_usage(self, call_id: str) -> Dict[str, Any]:
        return {"duration": 0, "cost": 0.0}

    async def get_number_capabilities(self, phone_number: str) -> Dict[str, Any]:
        return {"voice": True, "sms": True}


class TelnyxProvider(TelephonyProvider):
    def __init__(self):
        self.api_key = os.getenv("TELNYX_API_KEY")
        if not self.api_key:
            raise TelephonyConfigurationError(
                "Real telephony provider credentials are required to provision real numbers. "
                "Please configure TELNYX_API_KEY."
            )
        self.headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    async def search_numbers(self, country: str = "US", area_code: Optional[str] = None, number_type: str = "local", limit: int = 10) -> List[Dict[str, Any]]:
        return []
    async def get_number(self, phone_number_id: str) -> Dict[str, Any]:
        return {"id": phone_number_id, "status": "active", "provider": "telnyx"}
    async def provision_number(self, phone_number: str, country: str = "US", organization_id: str = "") -> Dict[str, Any]:
        return {"provider_number_id": f"telnyx_{uuid.uuid4().hex[:6]}", "phone_number": phone_number, "provider": "telnyx"}
    async def release_number(self, provider_number_id: str) -> bool:
        return True
    async def configure_webhook(self, provider_number_id: str, webhook_url: str) -> bool:
        return True
    async def configure_voice_route(self, provider_number_id: str, sip_trunk_id: str) -> bool:
        return True
    async def make_call(self, from_number: str, to_number: str, sip_uri: str) -> Dict[str, Any]:
        return {"call_id": f"TELNYX-CALL-{uuid.uuid4().hex[:6]}"}
    async def hangup_call(self, call_id: str) -> bool:
        return True
    async def get_call_status(self, call_id: str) -> Dict[str, Any]:
        return {"status": "completed"}
    async def get_call_usage(self, call_id: str) -> Dict[str, Any]:
        return {"duration": 0, "cost": 0.0}
    async def get_number_capabilities(self, phone_number: str) -> Dict[str, Any]:
        return {"voice": True, "sms": True}


class PlivoProvider(TelephonyProvider):
    def __init__(self):
        self.auth_id = os.getenv("PLIVO_AUTH_ID")
        self.auth_token = os.getenv("PLIVO_AUTH_TOKEN")
        if not self.auth_id or not self.auth_token:
            raise TelephonyConfigurationError(
                "Real telephony provider credentials are required to provision real numbers. "
                "Please configure PLIVO_AUTH_ID and PLIVO_AUTH_TOKEN."
            )
        self.auth = (self.auth_id, self.auth_token)

    async def search_numbers(self, country: str = "US", area_code: Optional[str] = None, number_type: str = "local", limit: int = 10) -> List[Dict[str, Any]]:
        return []
    async def get_number(self, phone_number_id: str) -> Dict[str, Any]:
        return {"id": phone_number_id, "status": "active", "provider": "plivo"}
    async def provision_number(self, phone_number: str, country: str = "US", organization_id: str = "") -> Dict[str, Any]:
        return {"provider_number_id": phone_number, "phone_number": phone_number, "provider": "plivo"}
    async def release_number(self, provider_number_id: str) -> bool:
        return True
    async def configure_webhook(self, provider_number_id: str, webhook_url: str) -> bool:
        return True
    async def configure_voice_route(self, provider_number_id: str, sip_trunk_id: str) -> bool:
        return True
    async def make_call(self, from_number: str, to_number: str, sip_uri: str) -> Dict[str, Any]:
        return {"call_id": f"PLIVO-CALL-{uuid.uuid4().hex[:6]}"}
    async def hangup_call(self, call_id: str) -> bool:
        return True
    async def get_call_status(self, call_id: str) -> Dict[str, Any]:
        return {"status": "completed"}
    async def get_call_usage(self, call_id: str) -> Dict[str, Any]:
        return {"duration": 0, "cost": 0.0}
    async def get_number_capabilities(self, phone_number: str) -> Dict[str, Any]:
        return {"voice": True, "sms": True}


async def get_telephony_provider(tenant_id: str = None) -> TelephonyProvider:
    """
    Get telephony provider dynamically based on connected credentials for the organization.
    If tenant_id is None, it defaults to the system configuration (useful for testing or fallback).
    """
    import json
    from backend.app.db.database import get_telephony_connection
    from backend.app.core.security import decrypt_data

    # If tenant_id is provided, try loading from db connection
    if tenant_id:
        conn = await get_telephony_connection(tenant_id)
        if conn and conn.get("status") == "connected" and conn.get("encrypted_credentials"):
            try:
                decrypted = decrypt_data(conn["encrypted_credentials"])
                creds = json.loads(decrypted)
                provider_name = conn["provider"].lower()
                
                if provider_name == "vobiz":
                    sandbox_mode = creds.get("sandbox_mode", True)
                    return VobizTelephonyProvider(
                        auth_id=creds.get("auth_id", ""),
                        auth_token=creds.get("auth_token", ""),
                        sandbox_mode=sandbox_mode
                    )
                else:
                    raise TelephonyConfigurationError(f"Unsupported connected provider: '{provider_name}'")
            except Exception as e:
                logger.error(f"Error decrypting/loading tenant provider connection: {e}")
                raise TelephonyConfigurationError("Your phone provider connection is invalid. Please reconnect.")
        else:
            raise TelephonyConfigurationError("Connect a phone provider to search for numbers and make calls.")



    # Fallback to system-level/environment configuration (for testing/backward-compatibility)
    provider_name = os.getenv("TELEPHONY_PROVIDER", "").lower()
    if not provider_name:
        raise TelephonyConfigurationError(
            "Phone provider credentials are not connected for this organization. "
            "Please go to Settings > Phone and connect Vobiz."
        )

    # Use system env credentials as fallback
    if provider_name == "vobiz":
        auth_id = os.getenv("VOBIZ_X_AUTH_ID") or os.getenv("VOBIZ_USERNAME")
        auth_token = os.getenv("VOBIZ_X_AUTH_TOKEN") or os.getenv("VOBIZ_PASSWORD")
        telephony_env = os.getenv("TELEPHONY_ENV", "sandbox").strip().lower()
        sandbox_mode = False if telephony_env == "production" else True
        if not auth_id or not auth_token:
             raise TelephonyConfigurationError("Real telephony provider credentials are required to provision real numbers.")
        return VobizTelephonyProvider(auth_id=auth_id, auth_token=auth_token, sandbox_mode=sandbox_mode)
    elif provider_name == "twilio":
        return TwilioProvider()
    elif provider_name == "telnyx":
        return TelnyxProvider()
    elif provider_name == "plivo":
        return PlivoProvider()
    else:
        raise TelephonyConfigurationError(f"Unsupported system provider: '{provider_name}'")

