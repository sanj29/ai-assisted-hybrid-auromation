from playwright.async_api import APIRequestContext


class ApiClient:
    def __init__(self, request: APIRequestContext, base_url: str):
        self.request = request
        self.base_url = base_url

    async def register(self, payload: dict):
        return await self.request.post(f"{self.base_url}/api/auth/register", data=payload)

    async def login(self, email: str, password: str):
        return await self.request.post(
            f"{self.base_url}/api/auth/login",
            data={"email": email, "password": password},
        )

    async def get_user_profile(self, token: str = None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return await self.request.get(f"{self.base_url}/api/user/profile", headers=headers)
