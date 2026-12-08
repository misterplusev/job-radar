import requests

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"


def session() -> requests.Session:
    client = requests.Session()
    client.headers.update(
        {
            "User-Agent": UA,
            "Accept": "text/html,application/json,*/*",
        }
    )
    return client

