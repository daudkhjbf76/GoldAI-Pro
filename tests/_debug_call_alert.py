import asyncio
from httpx import AsyncClient
from backend.app import app

async def run():
    async with AsyncClient(app=app, base_url='http://test') as client:
        await client.post('/api/v1/auth/register', json={'email':'debug@example.com','password':'StrongPass123!'})
        login = await client.post('/api/v1/auth/login', json={'email':'debug@example.com','password':'StrongPass123!'})
        token = login.json()['access_token']
        resp = await client.post('/api/v1/alerts/rules', headers={'Authorization':f'Bearer {token}'}, json={'name':'High Confidence','channel':'telegram','min_confidence':80.0})
        print('status', resp.status_code)
        try:
            print('json', resp.json())
        except Exception as e:
            print('body', resp.text)

asyncio.run(run())
