"""Network diagnostic tools."""

import asyncio
import socket
import ssl
from datetime import datetime
from typing import Optional

import httpx

from src.models.enums import RiskLevel, ToolCategory
from src.tools.base import BaseTool, ToolResult
from src.utils.logging import get_logger

logger = get_logger(__name__)


class PingHost(BaseTool):
    """Ping a host to check connectivity."""

    name = "ping_host"
    description = "Ping a host to check network connectivity and measure latency. Returns packet loss and round-trip times."
    category = ToolCategory.NETWORK
    risk_level = RiskLevel.LOW
    timeout_seconds = 30

    async def run(
        self,
        host: str,
        count: int = 4,
        timeout: int = 5,
    ) -> ToolResult:
        try:
            # Use system ping command
            cmd = ["ping", "-c", str(count), "-W", str(timeout), host]
            
            # Windows uses different ping syntax
            import sys
            if sys.platform == "win32":
                cmd = ["ping", "-n", str(count), "-w", str(timeout * 1000), host]

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=20)

            output = stdout.decode("utf-8", errors="replace")
            
            # Parse output
            packet_loss = None
            rtt_min = rtt_avg = rtt_max = None

            for line in output.split("\n"):
                if "packet loss" in line or "% loss" in line:
                    # Parse packet loss percentage
                    parts = line.split(",")
                    for part in parts:
                        if "%" in part:
                            try:
                                packet_loss = float(part.strip().split("%")[0])
                            except ValueError:
                                pass
                
                if "rtt min/avg/max" in line or "Minimum = " in line:
                    # Parse RTT stats
                    try:
                        if sys.platform == "win32":
                            # Windows: Minimum = 0ms, Maximum = 1ms, Average = 0ms
                            parts = line.split(",")
                            for part in parts:
                                if "Average" in part:
                                    rtt_avg = float(part.split("=")[1].strip().replace("ms", ""))
                        else:
                            # Linux: rtt min/avg/max/mdev = 0.123/0.456/0.789/0.111 ms
                            stats = line.split("=")[1].strip().split("/")
                            rtt_min = float(stats[0])
                            rtt_avg = float(stats[1])
                            rtt_max = float(stats[2])
                    except (IndexError, ValueError):
                        pass

            return ToolResult(
                success=proc.returncode == 0,
                data={
                    "host": host,
                    "packet_loss_percent": packet_loss,
                    "rtt_min_ms": rtt_min,
                    "rtt_avg_ms": rtt_avg,
                    "rtt_max_ms": rtt_max,
                    "raw_output": output,
                },
                logs=[f"Ping to {host}: {packet_loss}% loss, avg RTT: {rtt_avg}ms"] if rtt_avg else [output[:200]],
            )

        except asyncio.TimeoutError:
            return ToolResult(success=False, error=f"Ping to {host} timed out")
        except FileNotFoundError:
            # Fallback: try socket connection
            try:
                start = asyncio.get_event_loop().time()
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(host, 80),
                    timeout=10,
                )
                elapsed = (asyncio.get_event_loop().time() - start) * 1000
                writer.close()
                return ToolResult(
                    success=True,
                    data={"host": host, "reachable": True, "latency_ms": round(elapsed, 2)},
                )
            except Exception as e:
                return ToolResult(success=False, error=f"Ping command not available and socket fallback failed: {e}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class CheckPort(BaseTool):
    """Check if a TCP port is open on a host."""

    name = "check_port"
    description = "Check if a TCP port is open on a target host. Can check multiple ports."
    category = ToolCategory.NETWORK
    risk_level = RiskLevel.LOW

    async def run(
        self,
        host: str,
        ports: list,
        timeout: int = 5,
    ) -> ToolResult:
        results = []

        async def check_single_port(port: int) -> dict:
            try:
                start = asyncio.get_event_loop().time()
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(host, port),
                    timeout=timeout,
                )
                elapsed = (asyncio.get_event_loop().time() - start) * 1000
                writer.close()
                return {
                    "port": port,
                    "open": True,
                    "latency_ms": round(elapsed, 2),
                }
            except asyncio.TimeoutError:
                return {"port": port, "open": False, "error": "timeout"}
            except ConnectionRefusedError:
                return {"port": port, "open": False, "error": "connection_refused"}
            except Exception as e:
                return {"port": port, "open": False, "error": str(e)}

        # Check ports concurrently
        tasks = [check_single_port(port) for port in ports]
        results = await asyncio.gather(*tasks)

        open_ports = [r for r in results if r["open"]]
        
        return ToolResult(
            success=True,
            data={
                "host": host,
                "results": results,
                "open_ports": [r["port"] for r in open_ports],
                "closed_ports": [r["port"] for r in results if not r["open"]],
            },
        )


class DNSLookup(BaseTool):
    """Perform DNS lookups."""

    name = "dns_lookup"
    description = "Perform DNS A, AAAA, MX, TXT, NS, or CNAME lookups for a domain."
    category = ToolCategory.NETWORK
    risk_level = RiskLevel.LOW

    async def run(
        self,
        domain: str,
        record_type: str = "A",
        nameserver: Optional[str] = None,
    ) -> ToolResult:
        try:
            import dns.resolver
            import dns.exception

            resolver = dns.resolver.Resolver()
            if nameserver:
                resolver.nameservers = [nameserver]

            answers = resolver.resolve(domain, record_type)
            results = [str(rdata) for rdata in answers]

            return ToolResult(
                success=True,
                data={
                    "domain": domain,
                    "record_type": record_type,
                    "results": results,
                    "ttl": answers.rrset.ttl if hasattr(answers, "rrset") else None,
                },
            )

        except ImportError:
            # Fallback to socket
            try:
                if record_type == "A":
                    result = socket.gethostbyname(domain)
                    return ToolResult(
                        success=True,
                        data={"domain": domain, "record_type": "A", "results": [result]},
                    )
                else:
                    return ToolResult(
                        success=False,
                        error=f"dnspython not installed, only A records supported via socket",
                    )
            except Exception as e:
                return ToolResult(success=False, error=str(e))
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class GetNetworkConnections(BaseTool):
    """Get active network connections."""

    name = "get_network_connections"
    description = "Get a list of active network connections with optional filtering by state, protocol, or process."
    category = ToolCategory.NETWORK
    risk_level = RiskLevel.LOW

    async def run(
        self,
        state: Optional[str] = None,  # ESTABLISHED, LISTEN, TIME_WAIT, etc.
        protocol: Optional[str] = None,  # tcp, udp
        process_name: Optional[str] = None,
        local_port: Optional[int] = None,
    ) -> ToolResult:
        try:
            import psutil

            connections = []
            for conn in psutil.net_connections(kind="inet"):
                # Apply filters
                if state and conn.status != state:
                    continue
                if protocol and conn.type.name.lower() != protocol:
                    continue
                if local_port and conn.laddr and conn.laddr.port != local_port:
                    continue

                proc_name = None
                if conn.pid:
                    try:
                        proc = psutil.Process(conn.pid)
                        proc_name = proc.name()
                        if process_name and process_name.lower() not in proc_name.lower():
                            continue
                    except psutil.NoSuchProcess:
                        pass

                conn_info = {
                    "fd": conn.fd,
                    "family": conn.family.name,
                    "type": conn.type.name,
                    "local_addr": f"{conn.laddr.ip}:{conn.laddr.port}" if conn.laddr else None,
                    "remote_addr": f"{conn.raddr.ip}:{conn.raddr.port}" if conn.raddr else None,
                    "status": conn.status,
                    "pid": conn.pid,
                    "process_name": proc_name,
                }
                connections.append(conn_info)

            return ToolResult(
                success=True,
                data={
                    "connections": connections,
                    "total": len(connections),
                    "filters_applied": {
                        "state": state,
                        "protocol": protocol,
                        "process_name": process_name,
                        "local_port": local_port,
                    },
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class CurlRequest(BaseTool):
    """Make HTTP requests."""

    name = "curl_request"
    description = "Make HTTP GET, POST, PUT, DELETE requests to a URL. Returns status code, headers, and response body."
    category = ToolCategory.NETWORK
    risk_level = RiskLevel.LOW
    timeout_seconds = 30

    async def run(
        self,
        url: str,
        method: str = "GET",
        headers: Optional[dict] = None,
        data: Optional[str] = None,
        timeout: int = 30,
        follow_redirects: bool = True,
        verify_ssl: bool = True,
    ) -> ToolResult:
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=follow_redirects,
                verify=verify_ssl,
            ) as client:
                response = await client.request(
                    method=method.upper(),
                    url=url,
                    headers=headers,
                    content=data,
                )

                # Truncate large responses
                body = response.text[:10000]  # Limit to 10KB
                truncated = len(response.text) > 10000

                return ToolResult(
                    success=200 <= response.status_code < 400,
                    data={
                        "url": str(response.url),
                        "status_code": response.status_code,
                        "headers": dict(response.headers),
                        "body": body,
                        "truncated": truncated,
                        "elapsed_ms": response.elapsed.total_seconds() * 1000,
                    },
                    logs=[f"{method.upper()} {url} -> {response.status_code}"],
                )

        except httpx.TimeoutException:
            return ToolResult(success=False, error=f"Request to {url} timed out after {timeout}s")
        except httpx.ConnectError as e:
            return ToolResult(success=False, error=f"Connection error: {e}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class CheckSSLCertificate(BaseTool):
    """Check SSL certificate of a host."""

    name = "check_ssl_certificate"
    description = "Check SSL/TLS certificate of a remote host. Returns expiry date, issuer, and validity."
    category = ToolCategory.NETWORK
    risk_level = RiskLevel.LOW
    timeout_seconds = 15

    async def run(
        self,
        host: str,
        port: int = 443,
        timeout: int = 10,
    ) -> ToolResult:
        try:
            context = ssl.create_default_context()
            
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port, ssl=context),
                timeout=timeout,
            )

            # Get certificate info
            cert = writer.get_extra_info("peercert")
            ssl_obj = writer.get_extra_info("ssl_object")
            cipher = ssl_obj.cipher() if ssl_obj else None
            version = ssl_obj.version() if ssl_obj else None

            writer.close()

            if cert:
                not_after = cert.get("notAfter")
                not_before = cert.get("notBefore")
                subject = cert.get("subject")
                issuer = cert.get("issuer")
                san = cert.get("subjectAltName", [])

                # Calculate days until expiry
                days_until_expiry = None
                if not_after:
                    try:
                        expiry_date = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z")
                        days_until_expiry = (expiry_date - datetime.utcnow()).days
                    except ValueError:
                        pass

                return ToolResult(
                    success=True,
                    data={
                        "host": host,
                        "port": port,
                        "subject": subject,
                        "issuer": issuer,
                        "not_before": not_before,
                        "not_after": not_after,
                        "days_until_expiry": days_until_expiry,
                        "subject_alt_names": san,
                        "cipher": cipher[0] if cipher else None,
                        "tls_version": version,
                        "expired": days_until_expiry is not None and days_until_expiry < 0,
                        "expiring_soon": days_until_expiry is not None and 0 <= days_until_expiry <= 30,
                    },
                    logs=[f"SSL cert for {host} expires in {days_until_expiry} days"] if days_until_expiry else [],
                )
            else:
                return ToolResult(success=False, error="Could not retrieve certificate")

        except ssl.SSLError as e:
            return ToolResult(success=False, error=f"SSL error: {e}")
        except asyncio.TimeoutError:
            return ToolResult(success=False, error=f"SSL check timed out")
        except Exception as e:
            return ToolResult(success=False, error=str(e))
