from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.base import Base
from app.models import OidcLoginState
from app.services.auth import hash_token
from app.services.oidc import start_login


async def test_oidc_login_uses_discovery_pkce_state_and_nonce() -> None:
    issuer = "https://identity.example.org"

    def discovery(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/.well-known/openid-configuration"
        return httpx.Response(
            200,
            json={
                "issuer": issuer,
                "authorization_endpoint": f"{issuer}/authorize",
                "token_endpoint": f"{issuer}/token",
                "jwks_uri": f"{issuer}/keys",
            },
        )

    settings = Settings(
        app_env="test",
        oidc_issuer_url=issuer,
        oidc_client_id="autogov-test",
        oidc_redirect_uri="http://localhost:8080/api/auth/oidc/callback",
    )
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as database:
        login = await start_login(settings, database, httpx.MockTransport(discovery))
        query = parse_qs(urlparse(login.authorization_url).query)
        assert query["response_type"] == ["code"]
        assert query["code_challenge_method"] == ["S256"]
        assert query["state"] == [login.state]
        assert query["nonce"]
        assert query["code_challenge"]
        assert database.scalar(select(func.count()).select_from(OidcLoginState)) == 1
        state = database.scalar(select(OidcLoginState))
        assert state is not None
        assert state.state_hash == hash_token(login.state)
        assert login.state not in state.state_hash
