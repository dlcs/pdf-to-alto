import os
from urllib.parse import urlparse


def _get_boolean(env_name: str, fallback: str) -> bool:
    return os.environ.get(env_name, fallback).lower() in ("true", "t", "1")


DOWNLOAD_CHUNK_SIZE = int(os.environ.get("DOWNLOAD_CHUNK_SIZE", 2048))
WORKING_FOLDER = os.environ.get("WORKING_FOLDER", "./work")
REMOVE_WORK_DIR = _get_boolean("REMOVE_WORK_DIR", "True")
RESCALE_ALTO = _get_boolean("RESCALE_ALTO", "True")
MONITOR_SLEEP_SECS = float(os.environ.get("MONITOR_SLEEP_SECS", 30))
PREPEND_ID = _get_boolean("PREPEND_ID", "True")

# Handle "OPTIONAL_HEADERS_<Header-Name>" env vars
_OPTIONAL_HEADER_PREFIX = "OPTIONAL_HEADERS_"
_OPTIONAL_HOSTS_PREFIX = "OPTIONAL_HOSTS_"
OPTIONAL_HEADERS = {
    name[len(_OPTIONAL_HEADER_PREFIX) :]: value
    for name, value in os.environ.items()
    if name.startswith(_OPTIONAL_HEADER_PREFIX) and value
}
OPTIONAL_HEADER_HOSTS = {
    name[len(_OPTIONAL_HOSTS_PREFIX) :]: {
        host.strip().lower() for host in value.split(",") if host.strip()
    }
    for name, value in os.environ.items()
    if name.startswith(_OPTIONAL_HOSTS_PREFIX)
}


def headers_for(url: str) -> dict:
    """Optional headers configured for the host of the given url"""
    # exact hostname match only, switch to suffix matching if subdomains need covering
    host = (urlparse(url).hostname or "").lower()
    return {
        header: value
        for header, value in OPTIONAL_HEADERS.items()
        if not OPTIONAL_HEADER_HOSTS.get(header)
        or host in OPTIONAL_HEADER_HOSTS[header]
    }

# AWS
REGION = os.environ.get("AWS_REGION", "eu-west-1")
INCOMING_QUEUE = os.environ.get("INCOMING_QUEUE")
PRIORITY_QUEUE = os.environ.get("PRIORITY_QUEUE")  # Optional. Enables priority-first polling when set.
COMPLETED_TOPIC_ARN = os.environ.get("COMPLETED_TOPIC_ARN")

# LocalStack
LOCALSTACK = _get_boolean("LOCALSTACK", "False")
LOCALSTACK_ADDRESS = os.environ.get("LOCALSTACK_ADDRESS", "http://localhost:4566")
