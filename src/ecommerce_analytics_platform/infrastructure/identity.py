from uuid import UUID

import jwt


class EntraVerifier:
    def __init__(self, tenant: str, audience: str):
        host = f"https://login.microsoftonline.com/{UUID(tenant)}"
        self.issuer = f"{host}/v2.0"
        self.audience = str(UUID(audience))
        self.keys = jwt.PyJWKClient(f"{host}/discovery/v2.0/keys", timeout=5)

    def __call__(self, token: str) -> frozenset[str] | None:
        try:
            claims = jwt.decode(
                token,
                self.keys.get_signing_key_from_jwt(token).key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["exp", "iss", "aud", "sub", "scp"]},
            )
        except jwt.PyJWTError:
            return None
        roles = claims.get("roles", [])
        if not isinstance(claims["scp"], str) or "access_as_user" not in claims["scp"].split():
            return frozenset()
        return frozenset(x for x in roles if isinstance(x, str)) if isinstance(roles, list) else frozenset()
