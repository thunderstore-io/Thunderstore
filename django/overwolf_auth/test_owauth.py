import json
from typing import Any, Dict
from unittest.mock import Mock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from jwt import PyJWKClientError
from social_core.exceptions import AuthException  # type: ignore

from overwolf_auth import cached_jwk_client
from overwolf_auth.backends import OverwolfOAuth2, UserDetails
from overwolf_auth.cached_jwk_client import JWKS_URL, CachedJWKClient

ID_TOKEN = {
    "sub": "potato",
    "nickname": "fry",
    "picture": "https://upload.wikimedia.org/wikipedia/commons/0/02/Potato_with_sprouts.jpg",
    "preferred_username": "fry",
    "email": "fry@example.org",
    "email_verified": True,
}


@patch.object(OverwolfOAuth2, "_decode_response_jwt", return_value=ID_TOKEN)
def test_extra_data_is_returned(mocked_decode) -> None:
    extra_data = OverwolfOAuth2().extra_data(None, None, {})

    assert extra_data["email_verified"] == ID_TOKEN["email_verified"]
    assert extra_data["nickname"] == ID_TOKEN["nickname"]
    assert extra_data["picture"] == ID_TOKEN["picture"]
    assert extra_data["preferred_username"] == ID_TOKEN["preferred_username"]


@patch.object(OverwolfOAuth2, "_decode_response_jwt", return_value=ID_TOKEN)
def test_get_user_id_reads_correct_field(mocked_decode) -> None:
    details: UserDetails = {
        "username": "potato",
        "email": "fry@example.org",
        "fullname": "",
        "first_name": "",
        "last_name": "",
    }
    user_id = OverwolfOAuth2().get_user_id(details, {})

    assert user_id == details["username"]


@patch.object(OverwolfOAuth2, "_decode_response_jwt", return_value={})
def test_get_user_details_fails_on_missing_username(mocked_decode) -> None:
    with pytest.raises(AuthException) as exception_info:
        OverwolfOAuth2().get_user_details({})

    assert exception_info.value.backend == "JWT contained no username (sub)"


@patch.object(OverwolfOAuth2, "_decode_response_jwt", return_value=ID_TOKEN)
def test_get_user_details_returns_correct_data(mocked_decode) -> None:
    data = OverwolfOAuth2().get_user_details({})

    assert data["username"] == ID_TOKEN["sub"]
    assert data["email"] == ID_TOKEN["email"]
    assert data["fullname"] == ""
    assert data["first_name"] == ""
    assert data["last_name"] == ""


def test__decode_response_jwt_fails_on_missing_id_token() -> None:
    with pytest.raises(AuthException) as exception_info:
        OverwolfOAuth2()._decode_response_jwt({})

    assert exception_info.value.backend == "No id_token in auth response"


@override_settings(SOCIAL_AUTH_OVERWOLF_KEY="test")
@patch.object(CachedJWKClient, "clear_cache")
def test_cached_jwt_client_refetches_jwk_on_error(mocked_clear_cache) -> None:
    def args_storage_wrapper(func):
        """
        Wrapper for keeping records with what arguments a function was
        called with. Using the patch() method with a function that
        recursively calls itself seemed to lead to a situation where
        only the latest function call was stored.
        """

        def wrapper(*args, **kwargs):
            wrapper.call_args_list.append(args)
            return func(*args, **kwargs)

        wrapper.call_args_list = []
        return wrapper

    from overwolf_auth import cached_jwk_client

    wrapped_func = args_storage_wrapper(cached_jwk_client.decode_jwt)

    # Rubbish, decoding this will always fail.
    broken_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJuYW1lIjoiSm9obiBEb2UifQ.DjwRE2jZhren2Wt37t5hlVru6Myq4AhpGLiiefF69u8"

    with patch("overwolf_auth.cached_jwk_client.decode_jwt", new=wrapped_func):
        with pytest.raises(PyJWKClientError):
            cached_jwk_client.decode_jwt(broken_jwt, False)

        # When the client fails the first time, it should clear the
        # cache and call itself recursively with reraise flag set to
        # True. Due to broken JWT, this will also fail.
        assert len(wrapped_func.call_args_list) == 2
        assert wrapped_func.call_args_list[0] == (broken_jwt, False)
        assert wrapped_func.call_args_list[1] == (broken_jwt, True)

    # Cached JWK client should clear the cache whenever decoding a JWT fails.
    mocked_clear_cache.call_count == 2


def _get_jwk(private_key: rsa.RSAPrivateKey, key_id: str) -> Dict[str, Any]:
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    return {**jwk, "kid": key_id, "use": "sig", "alg": "RS256"}


def _get_id_token(private_key: rsa.RSAPrivateKey, key_id: str) -> str:
    return jwt.encode(
        {**ID_TOKEN, "aud": "test"},
        private_key,
        algorithm="RS256",
        headers={"kid": key_id},
    )


@override_settings(SOCIAL_AUTH_OVERWOLF_KEY="test")
@pytest.mark.parametrize("rotated_key_id", ("old-key-id", "new-key-id"))
def test_decode_jwt_recovers_from_key_rotation(rotated_key_id: str) -> None:
    old_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    new_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwks = {"keys": [_get_jwk(old_key, "old-key-id")]}

    with patch.object(
        cached_jwk_client, "jwk_client", CachedJWKClient(JWKS_URL)
    ), patch.object(
        cached_jwk_client.requests, "get", return_value=Mock(json=lambda: jwks)
    ) as mocked_get:
        # The first decode caches the old key set.
        token = _get_id_token(old_key, "old-key-id")
        assert cached_jwk_client.decode_jwt(token)["sub"] == ID_TOKEN["sub"]
        assert cached_jwk_client.decode_jwt(token)["sub"] == ID_TOKEN["sub"]
        assert mocked_get.call_count == 1

        jwks["keys"] = [_get_jwk(new_key, rotated_key_id)]
        token = _get_id_token(new_key, rotated_key_id)
        assert cached_jwk_client.decode_jwt(token)["sub"] == ID_TOKEN["sub"]
        assert mocked_get.call_count == 2
