import http.server
import os
import re
import socketserver
import urllib.parse
import urllib.request

PORT = int(os.environ.get("PORT", "8000"))
SUBWAY_API_KEY = os.environ.get("SUBWAY_API_KEY", "").strip()
BUS_API_KEY = os.environ.get("BUS_API_KEY", "").strip()


def append_key_if_missing(url: str, key: str, param_name: str = "serviceKey") -> str:
    if not key:
        return url
    parsed = urllib.parse.urlparse(url)
    query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    has_key = any(k.lower() == param_name.lower() and v.strip() != "" for k, v in query_pairs)
    if has_key:
        return url
    # 빈 serviceKey가 있으면 값만 채우고, 없으면 새로 추가
    updated_pairs = []
    replaced = False
    for k, v in query_pairs:
        if k.lower() == param_name.lower() and v.strip() == "":
            updated_pairs.append((k, key))
            replaced = True
        else:
            updated_pairs.append((k, v))
    if not replaced:
        updated_pairs.append((param_name, key))
    new_query = urllib.parse.urlencode(updated_pairs)
    return urllib.parse.urlunparse(parsed._replace(query=new_query))


def inject_subway_key(path: str, key: str) -> str:
    if not key:
        return path
    parsed = urllib.parse.urlparse(path)
    clean_path = parsed.path

    # 예: /api/subway//xml/realtimeStationArrival/... 또는 /api/subway/sample/xml/...
    # /api/subway/<key>/<type>/<service>/... 형태에서 <key>가 비었거나 'sample'일 때 교체
    match = re.match(r"^(/api/subway/)([^/]*)(/(?:xml|json)/.+)$", clean_path)
    if match:
        prefix, current_key, rest = match.groups()
        if not current_key.strip() or current_key.strip().lower() in {"sample", "open", "null", "undefined"}:
            clean_path = f"{prefix}{urllib.parse.quote(key)}{rest}"
    else:
        # 예: /api/subway/xml/realtimeStationArrival/... 처럼 키 세그먼트 자체가 없는 경우
        match_no_key = re.match(r"^(/api/subway)(/(?:xml|json)/.+)$", clean_path)
        if match_no_key:
            prefix, rest = match_no_key.groups()
            clean_path = f"{prefix}/{urllib.parse.quote(key)}{rest}"

    return urllib.parse.urlunparse(parsed._replace(path=clean_path))


class TransitProxyHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/subway/"):
            subway_path = inject_subway_key(self.path, SUBWAY_API_KEY)
            target_url = "http://swopenapi.seoul.go.kr" + subway_path
            self.proxy_request(target_url)
        elif self.path.startswith("/api/seoulbus/"):
            sub_path = self.path.replace("/api/seoulbus/", "", 1)
            target_url = "http://ws.bus.go.kr/api/rest/" + sub_path
            target_url = append_key_if_missing(target_url, BUS_API_KEY, "serviceKey")
            self.proxy_request(target_url)
        else:
            super().do_GET()

    def proxy_request(self, url):
        try:
            with urllib.request.urlopen(url, timeout=10) as response:
                data = response.read()
                self.send_response(200)
                self.send_header(
                    "Content-Type",
                    response.headers.get("Content-Type", "application/xml; charset=utf-8"),
                )
                self.end_headers()
                self.wfile.write(data)
        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(str(e).encode("utf-8"))


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    with ReusableTCPServer(("0.0.0.0", PORT), TransitProxyHandler) as httpd:
        print(f"실시간 대중교통 서버 실행 중: http://0.0.0.0:{PORT}")
        httpd.serve_forever()