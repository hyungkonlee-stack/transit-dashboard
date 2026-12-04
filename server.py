import http.server
import os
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
    has_key = any(k.lower() == param_name.lower() for k, _ in query_pairs)
    if has_key:
        return url
    query_pairs.append((param_name, key))
    new_query = urllib.parse.urlencode(query_pairs)
    return urllib.parse.urlunparse(parsed._replace(query=new_query))


class TransitProxyHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/subway/"):
            target_url = "http://swopenapi.seoul.go.kr" + self.path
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