from pathlib import Path

from hub.trust import Certificate


def path_literal(path: Path) -> str:
    value = str(path)
    if not path.is_absolute() or any(ch in value for ch in '\r\n"\\$;'):
        raise ValueError("Invalid proxy path")
    return f'"{value}"'


def proxy_headers(channel: str) -> str:
    node = "$echotrace_node" if channel == "node" else '""'
    cookie = "$http_cookie" if channel == "staff" else '""'
    scheme = "http" if channel == "public" else "https"
    authorization = "$http_authorization" if channel == "staff" else '""'
    address = "$remote_addr" if channel == "staff" else '""'
    return f"""
        proxy_pass http://echotrace;
        proxy_set_header Host echotrace.local;
        proxy_set_header X-Echotrace-Channel {channel};
        proxy_set_header X-Echotrace-Node {node};
        proxy_set_header Cookie {cookie};
        proxy_set_header Authorization {authorization};
        proxy_set_header X-Echotrace-Address {address};
        proxy_set_header X-Forwarded-For "";
        proxy_set_header X-Forwarded-Proto {scheme};
        proxy_set_header X-Forwarded-Host "";
        proxy_set_header Forwarded "";
    """


def nginx_config(
    root: Path,
    socket: Path,
    server: Certificate,
    node_ca: Path,
    *,
    host: str = "0.0.0.0",
    ports: tuple[int, int, int] = (80, 443, 8443),
) -> str:
    if (
        host not in {"127.0.0.1", "0.0.0.0"}
        or len(set(ports)) != 3
        or any(not 1 <= port <= 65535 for port in ports)
    ):
        raise ValueError("Invalid HTTP listeners")
    http, https, node_port = ports
    cert = f"ssl_certificate {path_literal(server.certificate)};"
    key = f"ssl_certificate_key {path_literal(server.key)};"
    public = proxy_headers("public")
    staff = proxy_headers("staff")
    node = proxy_headers("node")
    socket_target = path_literal(socket)
    return f"""
pid {path_literal(root / "nginx.pid")};
error_log {path_literal(root / "nginx-error.log")} notice;
events {{ worker_connections 128; }}
http {{
    access_log off;
    client_body_temp_path {path_literal(root / "client-body")};
    proxy_temp_path {path_literal(root / "proxy")};
    client_max_body_size 1m;
    proxy_connect_timeout 2s;
    proxy_read_timeout 15s;
    ssl_protocols TLSv1.2 TLSv1.3;
    upstream echotrace {{ server "unix:{socket_target[1:-1]}"; }}
    map $ssl_client_s_dn $echotrace_node {{
        default "";
        ~^CN=(?<node_name>[a-z0-9-]+)$ $node_name;
    }}
    server {{
        listen {host}:{http};
        server_name echotrace.local;
        if ($host != echotrace.local) {{ return 421; }}
        if ($request_method !~ ^(GET|HEAD)$) {{ return 404; }}
        location /visit/ {{ {public} }}
        location = / {{ return 308 https://echotrace.local/; }}
        location / {{ return 404; }}
    }}
    server {{
        listen {host}:{https} ssl;
        server_name echotrace.local;
        {cert} {key}
        if ($host != echotrace.local) {{ return 421; }}
        location / {{ {staff} }}
    }}
    server {{
        listen {host}:{node_port} ssl;
        server_name echotrace.local;
        {cert} {key}
        ssl_client_certificate {path_literal(node_ca)};
        ssl_verify_client on;
        if ($host != echotrace.local) {{ return 421; }}
        if ($request_method !~ ^(GET|HEAD)$) {{ return 404; }}
        location /node/v1/content/ {{ {node} }}
        location / {{ return 404; }}
    }}
}}
"""
