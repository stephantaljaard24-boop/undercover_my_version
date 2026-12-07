"""Signing a request for AgentCore with AWS Signature Version 4."""

from typing import cast

import boto3
import httpx
from botocore.auth import SigV4Auth as BotocoreSigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials, ReadOnlyCredentials

SERVICE = "bedrock-agentcore"
SIGNED = ("Authorization", "X-Amz-Date", "X-Amz-Security-Token")


class SigV4Auth(httpx.Auth):
    """Sign each request, as boto3 does for its own calls."""

    requires_request_body = True

    def __init__(
        self,
        credentials: Credentials | ReadOnlyCredentials,
        region: str,
        service: str = SERVICE,
    ):
        self.credentials = credentials
        self.region = region
        self.service = service

    def auth_flow(self, request: httpx.Request):
        headers = {
            "Host": request.url.netloc.decode(),
            "Content-Type": request.headers.get("content-type", ""),
        }
        signed = AWSRequest(
            method=request.method,
            url=str(request.url),
            data=request.content,
            headers=headers,
        )
        credentials = cast(Credentials, self.credentials)
        signer = BotocoreSigV4Auth(credentials, self.service, self.region)
        signer.add_auth(signed)
        for name in SIGNED:
            if name in signed.headers:
                request.headers[name] = signed.headers[name]
        yield request


def signer() -> SigV4Auth:
    """A signer with the credentials and region the AWS CLI uses."""
    session = boto3.Session()
    credentials = session.get_credentials()
    if credentials is None or session.region_name is None:
        raise RuntimeError("Set up the AWS CLI's credentials and region")
    return SigV4Auth(credentials.get_frozen_credentials(), session.region_name)
