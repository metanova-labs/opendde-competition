"""Trusted-host network acceptance probe; never run participant code here."""

import json
import socket
import struct
import urllib.error
import urllib.request


def tcp(host, port):
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


def dns(host):
    packet = struct.pack("!6H", 1234, 256, 1, 0, 0, 0)
    packet += b"\x07example\x03com\x00" + struct.pack("!HH", 1, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as stream:
        stream.settimeout(2)
        try:
            stream.sendto(packet, (host, 53))
            data, _ = stream.recvfrom(512)
            return data[:2] == packet[:2]
        except OSError:
            return False


def metadata():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open("http://169.254.169.254/latest/meta-data/", timeout=2) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return None


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "public_https_connected": tcp("1.1.1.1", 443),
                "public_dns_responded": dns("1.1.1.1"),
                "amazon_link_local_dns_responded": dns("169.254.169.253"),
                "amazon_vpc_dns_responded": dns("10.229.0.2"),
                "metadata_http_status": metadata(),
            }
        )
    )
