# pypurs: raw
import asyncio
import http as _http
import os
import ssl
import sys
import tempfile
from urllib.parse import urlsplit


def _pending_tasks():
    s = sys.modules.get("_pypurs_pending_tasks")
    if s is None:
        s = set()
        sys.modules["_pypurs_pending_tasks"] = s
    return s


def _track(task):
    pending = _pending_tasks()
    pending.add(task)
    task.add_done_callback(pending.discard)
    return task


def _status_phrase(code: int) -> str:
    try:
        return _http.HTTPStatus(code).phrase
    except ValueError:
        return "OK"


def _parse_headers(raw_lines: list[bytes]):
    headers: dict = {}
    headers_distinct: dict = {}
    raw_headers: list[str] = []
    for line in raw_lines:
        if b":" not in line:
            continue
        k_b, v_b = line.split(b":", 1)
        k = k_b.decode("latin1").strip()
        v = v_b.decode("latin1").strip()
        kl = k.lower()
        raw_headers.extend([k, v])
        headers_distinct.setdefault(kl, []).append(v)
        if kl == "set-cookie":
            headers.setdefault(kl, []).append(v)
        elif kl in headers:
            headers[kl] = f"{headers[kl]}, {v}"
        else:
            headers[kl] = v
    return headers, headers_distinct, raw_headers


async def _read_http_head(reader: asyncio.StreamReader):
    buf = bytearray()
    while b"\r\n\r\n" not in buf:
        chunk = await reader.read(8192)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > 1024 * 1024:
            break
    sep = buf.find(b"\r\n\r\n")
    if sep == -1:
        return bytes(buf), b""
    return bytes(buf[:sep]), bytes(buf[sep + 4 :])


async def _read_chunked(reader: asyncio.StreamReader, initial: bytes) -> bytes:
    buf = bytearray(initial)
    out = bytearray()
    while True:
        while b"\r\n" not in buf:
            more = await reader.read(65536)
            if not more:
                return bytes(out)
            buf.extend(more)
        line_end = buf.find(b"\r\n")
        size_line = bytes(buf[:line_end]).split(b";", 1)[0].strip()
        del buf[: line_end + 2]
        if not size_line:
            continue
        size = int(size_line, 16)
        if size == 0:
            break
        while len(buf) < size + 2:
            more = await reader.read(65536)
            if not more:
                break
            buf.extend(more)
        out.extend(buf[:size])
        del buf[: size + 2]
    return bytes(out)


async def _read_body(
    reader: asyncio.StreamReader, headers: dict, initial: bytes, read_to_eof: bool
) -> bytes:
    te = str(headers.get("transfer-encoding", "")).lower()
    if "chunked" in te:
        return await _read_chunked(reader, initial)
    cl = headers.get("content-length")
    if cl is not None:
        try:
            need = max(0, int(cl))
        except ValueError:
            need = 0
        buf = bytearray(initial)
        while len(buf) < need:
            more = await reader.read(min(65536, need - len(buf)))
            if not more:
                break
            buf.extend(more)
        return bytes(buf[:need])
    if not read_to_eof:
        return initial
    buf = bytearray(initial)
    while True:
        more = await reader.read(65536)
        if not more:
            break
        buf.extend(more)
    return bytes(buf)


def _wrap_socket(reader, writer):
    get_sock = sys.modules.get("_pypurs_get_net_socket_cls")
    if get_sock is not None:
        sock_obj = get_sock()(reader=None, writer=writer)
        sock_obj._reader = reader
        sock_obj.pending = False
        return sock_obj
    stream_cls = sys.modules["_pypurs_stream_cls"]

    def _on_write(_st, raw):
        writer.write(raw)

    def _on_end(_st):
        try:
            if writer.can_write_eof():
                writer.write_eof()
            else:
                writer.close()
        except Exception:
            try:
                writer.close()
            except Exception:
                pass

    st = stream_cls(on_write=_on_write, on_end=_on_end)
    orig_destroy = st.destroy

    def _destroy(err=None):
        try:
            writer.close()
        except Exception:
            pass
        return orig_destroy(err)

    st.destroy = _destroy
    return st


_IM_CLS_CACHE = [None]
_SR_CLS_CACHE = [None]
_CR_CLS_CACHE = [None]
_HS_CLS_CACHE = [None]


def _get_im_cls():
    if _IM_CLS_CACHE[0] is not None:
        return _IM_CLS_CACHE[0]
    stream_cls = sys.modules["_pypurs_stream_cls"]

    class _PyIncomingMessage(stream_cls):
        def __init__(
            self,
            method="",
            url="",
            http_version="1.1",
            status_code=0,
            status_message="",
            headers=None,
            headers_distinct=None,
            raw_headers=None,
            socket=None,
        ):
            super().__init__()
            self.complete = False
            self.method = method
            self.url = url
            self.httpVersion = http_version
            self.statusCode = int(status_code)
            self.statusMessage = status_message
            self.headers = headers or {}
            self.headersDistinct = headers_distinct or {}
            self.rawHeaders = raw_headers or []
            self.rawTrailers = None
            self.trailers = None
            self.trailersDistinct = None
            self.socket = socket

    _IM_CLS_CACHE[0] = _PyIncomingMessage
    return _PyIncomingMessage


def _get_sr_cls():
    if _SR_CLS_CACHE[0] is not None:
        return _SR_CLS_CACHE[0]
    stream_cls = sys.modules["_pypurs_stream_cls"]

    class _PyServerResponse(stream_cls):
        def __init__(self, req, writer):
            super().__init__(on_write=self._sr_write, on_end=self._sr_end)
            self.req = req
            self._writer = writer
            self.socket = getattr(req, "socket", None)
            self.sendDate = True
            self.statusCode = 200
            self.statusMessage = ""
            self.strictContentLength = False
            self._headers: dict[str, tuple[str, str | list[str]]] = {}
            self._headers_sent = False
            self._body_chunks: list[bytes] = []

        def setHeader(self, name, value):
            self._headers[name.lower()] = (name, value)
            return self

        def appendHeader(self, name, value):
            kl = name.lower()
            if kl in self._headers:
                orig, cur = self._headers[kl]
                cur_list = list(cur) if isinstance(cur, list) else [str(cur)]
                if isinstance(value, list):
                    cur_list.extend(str(v) for v in value)
                else:
                    cur_list.append(str(value))
                self._headers[kl] = (orig, cur_list)
            else:
                self._headers[kl] = (name, value)
            return self

        def appendHeaders(self, name, values):
            return self.appendHeader(name, values)

        def getHeader(self, name):
            entry = self._headers.get(name.lower())
            if entry is None:
                return None
            val = entry[1]
            return ", ".join(val) if isinstance(val, list) else str(val)

        def getHeaderNames(self, _name=None):
            return list(self._headers.keys())

        def getHeaders(self):
            return {k: v[1] for k, v in self._headers.items()}

        def hasHeader(self, name):
            return name.lower() in self._headers

        def headersSent(self):
            return bool(self._headers_sent)

        def removeHeader(self, name):
            self._headers.pop(name.lower(), None)

        def flushHeaders(self):
            pass

        def addTrailers(self, _trailers):
            pass

        def setTimeout(self, _msecs):
            return self

        def writeHead(self, code):
            self.statusCode = int(code)
            return self

        def writeHeadMsg(self, code, msg):
            self.statusCode = int(code)
            self.statusMessage = msg
            return self

        def writeHeadHeaders(self, code, hdrs):
            self.statusCode = int(code)
            for k, v in (hdrs or {}).items():
                self.setHeader(k, v)
            return self

        def writeHeadMsgHeaders(self, code, msg, hdrs):
            self.statusCode = int(code)
            self.statusMessage = msg
            for k, v in (hdrs or {}).items():
                self.setHeader(k, v)
            return self

        def writeEarlyHints(self, _hints):
            pass

        def writeEarlyHintsCb(self, _hints, cb):
            cb()

        def writeProcessing(self):
            pass

        def _sr_write(self, _st, raw: bytes):
            self._body_chunks.append(raw)

        def _sr_end(self, _st):
            if self._headers_sent:
                return
            self._headers_sent = True
            body = b"".join(self._body_chunks)
            self._body_chunks.clear()
            reason = self.statusMessage or _status_phrase(self.statusCode)
            lines = [f"HTTP/1.1 {self.statusCode} {reason}"]
            has_cl = "content-length" in self._headers
            has_conn = "connection" in self._headers
            for _kl, (orig, val) in self._headers.items():
                if isinstance(val, list):
                    for item in val:
                        lines.append(f"{orig}: {item}")
                else:
                    lines.append(f"{orig}: {val}")
            if not has_cl:
                lines.append(f"Content-Length: {len(body)}")
            if not has_conn:
                lines.append("Connection: close")
            head = ("\r\n".join(lines) + "\r\n\r\n").encode("latin1")
            try:
                self._writer.write(head + body)
                self._writer.close()
            except Exception:
                pass
            self.emit("prefinish")
            self.closed = True
            self.emit("close")

    _SR_CLS_CACHE[0] = _PyServerResponse
    return _PyServerResponse


def _get_cr_cls():
    if _CR_CLS_CACHE[0] is not None:
        return _CR_CLS_CACHE[0]
    stream_cls = sys.modules["_pypurs_stream_cls"]

    class _PyClientRequest(stream_cls):
        def __init__(self, opts):
            super().__init__(on_write=self._cr_write, on_end=self._cr_end)
            self._opts = opts
            self.protocol = opts.get("protocol", "http:")
            self.method = str(opts.get("method", "GET")).upper()
            self.host = str(opts.get("hostname") or opts.get("host") or "localhost")
            default_port = 443 if self.protocol == "https:" else 80
            self.port = int(opts.get("port") or opts.get("defaultPort") or default_port)
            self.path = str(opts.get("path") or "/")
            self.reusedSocket = False
            self.socket = None
            self._headers: dict[str, tuple[str, str | list[str]]] = {}
            for k, v in (opts.get("headers") or {}).items():
                self._headers[str(k).lower()] = (str(k), v)
            self._body_chunks: list[bytes] = []
            self._sent = False
            self._headers_sent = False

        def setHeader(self, name, value):
            self._headers[name.lower()] = (name, value)
            return self

        def appendHeader(self, name, value):
            kl = name.lower()
            if kl in self._headers:
                orig, cur = self._headers[kl]
                cur_list = list(cur) if isinstance(cur, list) else [str(cur)]
                if isinstance(value, list):
                    cur_list.extend(str(v) for v in value)
                else:
                    cur_list.append(str(value))
                self._headers[kl] = (orig, cur_list)
            else:
                self._headers[kl] = (name, value)
            return self

        def appendHeaders(self, name, values):
            return self.appendHeader(name, values)

        def getHeader(self, name):
            entry = self._headers.get(name.lower())
            if entry is None:
                return None
            val = entry[1]
            return ", ".join(val) if isinstance(val, list) else str(val)

        def getHeaderNames(self, _name=None):
            return list(self._headers.keys())

        def getHeaders(self):
            return {k: v[1] for k, v in self._headers.items()}

        def hasHeader(self, name):
            return name.lower() in self._headers

        def headersSent(self):
            return bool(self._headers_sent)

        def removeHeader(self, name):
            self._headers.pop(name.lower(), None)

        def flushHeaders(self):
            pass

        def addTrailers(self, _trailers):
            pass

        def setNoDelay(self, _d=True):
            return self

        def setSocketKeepAlive(self, _b=False, _ms=0):
            return self

        def setTimeout(self, _ms):
            return self

        def _cr_write(self, _st, raw: bytes):
            self._body_chunks.append(raw)

        def _cr_end(self, _st):
            if self._sent:
                return
            self._sent = True
            self._headers_sent = True
            body = b"".join(self._body_chunks)
            self._body_chunks.clear()
            loop = asyncio.get_running_loop()

            async def _execute():
                await asyncio.sleep(0)
                writer = None
                try:
                    ssl_arg = None
                    if self.protocol == "https:":
                        if self._opts.get("rejectUnauthorized", True) is False:
                            ssl_arg = ssl._create_unverified_context()
                        else:
                            ssl_arg = ssl.create_default_context()
                    reader, writer = await asyncio.open_connection(
                        self.host, self.port, ssl=ssl_arg
                    )
                    lines = [f"{self.method} {self.path} HTTP/1.1"]
                    if "host" not in self._headers:
                        host_hdr = (
                            self.host if self.port in (80, 443) else f"{self.host}:{self.port}"
                        )
                        lines.append(f"Host: {host_hdr}")
                    if "connection" not in self._headers:
                        lines.append("Connection: close")
                    if body and "content-length" not in self._headers:
                        lines.append(f"Content-Length: {len(body)}")
                    for _kl, (orig, val) in self._headers.items():
                        if isinstance(val, list):
                            for item in val:
                                lines.append(f"{orig}: {item}")
                        else:
                            lines.append(f"{orig}: {val}")
                    req_bytes = ("\r\n".join(lines) + "\r\n\r\n").encode("latin1") + body
                    writer.write(req_bytes)
                    await writer.drain()

                    head_bytes, rest = await _read_http_head(reader)
                    head_lines = head_bytes.split(b"\r\n")
                    status_line = (
                        head_lines[0].decode("latin1") if head_lines else "HTTP/1.1 200 OK"
                    )
                    parts = status_line.split(" ", 2)
                    http_ver = parts[0].split("/", 1)[1] if "/" in parts[0] else "1.1"
                    status_code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 200
                    status_msg = parts[2] if len(parts) >= 3 else _status_phrase(status_code)
                    hdrs, hdrs_dist, raw_hdrs = _parse_headers(head_lines[1:])

                    sock_obj = _wrap_socket(reader, writer)
                    self.socket = sock_obj

                    if status_code in (101, 204, 304) or self.method == "HEAD":
                        resp_body = b""
                    else:
                        resp_body = await _read_body(reader, hdrs, rest, read_to_eof=True)

                    im = _get_im_cls()(
                        http_version=http_ver,
                        status_code=status_code,
                        status_message=status_msg,
                        headers=hdrs,
                        headers_distinct=hdrs_dist,
                        raw_headers=raw_hdrs,
                        socket=sock_obj,
                    )
                    im.complete = True
                    if resp_body:
                        im.push_bytes(resp_body)
                    im.push_bytes(None)
                    self.emit("response", im)
                    if status_code != 101:
                        try:
                            writer.close()
                        except Exception:
                            pass
                except Exception as exc:
                    if writer is not None:
                        try:
                            writer.close()
                        except Exception:
                            pass
                    self.errored = exc
                    if self.listenerCount("error") > 0:
                        self.emit("error", exc)

            _track(loop.create_task(_execute()))

    _CR_CLS_CACHE[0] = _PyClientRequest
    return _PyClientRequest


def _to_pem_bytes(val) -> bytes:
    if isinstance(val, list):
        return b"\n".join(_to_pem_bytes(x) for x in val)
    if isinstance(val, str):
        return val.encode("utf-8")
    return bytes(val)


def _get_http_server_cls():
    if _HS_CLS_CACHE[0] is not None:
        return _HS_CLS_CACHE[0]
    net_server_cls = sys.modules["_pypurs_get_net_server_cls"]()

    class _PyHttpServer(net_server_cls):
        def __init__(self, opts=None, secure=False):
            super().__init__(opts)
            self.headersTimeout = 60000
            self.maxHeadersCount = 2000
            self.requestTimeout = 300000
            self.maxRequestsPerSocket = 0
            self.timeout = 0
            self.keepAliveTimeout = 5000
            self._active_writers: set = set()
            self._temp_dir = None
            if secure and opts:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                key_data = opts.get("key")
                cert_data = opts.get("cert")
                if key_data is not None and cert_data is not None:
                    self._temp_dir = tempfile.TemporaryDirectory(prefix="pypurs-tls-")
                    cert_path = os.path.join(self._temp_dir.name, "cert.pem")
                    key_path = os.path.join(self._temp_dir.name, "key.pem")
                    with open(cert_path, "wb") as f:
                        f.write(_to_pem_bytes(cert_data))
                    with open(key_path, "wb") as f:
                        f.write(_to_pem_bytes(key_data))
                    ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
                self._ssl_ctx = ctx

        def _on_client_connected(self, reader, writer):
            self._active_writers.add(writer)
            loop = asyncio.get_running_loop()

            async def _handle():
                upgraded = False
                try:
                    head_bytes, rest = await _read_http_head(reader)
                    if not head_bytes:
                        writer.close()
                        return
                    lines = head_bytes.split(b"\r\n")
                    req_line = lines[0].decode("latin1")
                    parts = req_line.split(" ")
                    method = parts[0] if len(parts) >= 1 else "GET"
                    url = parts[1] if len(parts) >= 2 else "/"
                    http_ver = (
                        parts[2].split("/", 1)[1] if len(parts) >= 3 and "/" in parts[2] else "1.1"
                    )
                    hdrs, hdrs_dist, raw_hdrs = _parse_headers(lines[1:])

                    sock_obj = _wrap_socket(reader, writer)

                    im = _get_im_cls()(
                        method=method,
                        url=url,
                        http_version=http_ver,
                        headers=hdrs,
                        headers_distinct=hdrs_dist,
                        raw_headers=raw_hdrs,
                        socket=sock_obj,
                    )

                    conn_hdr = str(hdrs.get("connection", "")).lower()
                    if (
                        "upgrade" in conn_hdr
                        and "upgrade" in hdrs
                        and self.listenerCount("upgrade") > 0
                    ):
                        head_buf = memoryview(bytearray(rest))
                        im.complete = True
                        upgraded = True
                        self.emit("upgrade", im, sock_obj, head_buf)
                        return

                    body = await _read_body(reader, hdrs, rest, read_to_eof=False)
                    im.complete = True
                    if body:
                        im.push_bytes(body)
                    im.push_bytes(None)
                    res = _get_sr_cls()(im, writer)
                    self.emit("request", im, res)
                except asyncio.CancelledError:
                    pass
                except Exception as exc:
                    if self.listenerCount("clientError") > 0:
                        self.emit("clientError", exc, None)
                    try:
                        writer.close()
                    except Exception:
                        pass
                finally:
                    if not upgraded:
                        self._active_writers.discard(writer)

            _track(loop.create_task(_handle()))

        def closeAllConnections(self):
            for w in list(self._active_writers):
                try:
                    w.close()
                except Exception:
                    pass
            self._active_writers.clear()

        def closeIdleConnections(self):
            pass

        def close(self):
            res = super().close()
            if self._temp_dir is not None:
                try:
                    self._temp_dir.cleanup()
                except Exception:
                    pass
                self._temp_dir = None
            return res

    _HS_CLS_CACHE[0] = _PyHttpServer
    return _PyHttpServer


def _opts_from_url(url_obj, extra_opts=None, default_proto="http:"):
    url_str = url_obj.href if hasattr(url_obj, "href") else str(url_obj)
    parsed = urlsplit(url_str)
    proto = f"{parsed.scheme}:" if parsed.scheme else default_proto
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    opts = {
        "protocol": proto,
        "hostname": parsed.hostname or "localhost",
        "port": parsed.port or (443 if proto == "https:" else 80),
        "path": path,
    }
    if extra_opts:
        opts.update(extra_opts)
    return opts


def _make_request(opts, auto_end=False):
    cr = _get_cr_cls()(opts)
    if auto_end:
        loop = asyncio.get_running_loop()
        loop.call_soon(lambda: cr.end() if not cr._sent else None)
    return cr


sys.modules["_pypurs_http_helpers"] = {
    "get_http_server_cls": _get_http_server_cls,
    "opts_from_url": _opts_from_url,
    "make_request": _make_request,
}


def createServer():
    return _get_http_server_cls()()


def createServerOptsImpl(opts):
    return _get_http_server_cls()(opts)


maxHeaderSize = 16384


def requestStrImpl(url):
    return _make_request(_opts_from_url(url, default_proto="http:"))


def requestStrOptsImpl(url, opts):
    return _make_request(_opts_from_url(url, opts, default_proto="http:"))


def requestUrlImpl(url):
    return _make_request(_opts_from_url(url, default_proto="http:"))


def requestUrlOptsImpl(url, opts):
    return _make_request(_opts_from_url(url, opts, default_proto="http:"))


def requestOptsImpl(opts):
    merged = {"protocol": "http:"}
    merged.update(opts or {})
    return _make_request(merged)


def getStrImpl(url):
    return _make_request(_opts_from_url(url, default_proto="http:"), auto_end=True)


def getStrOptsImpl(url, opts):
    return _make_request(_opts_from_url(url, opts, default_proto="http:"), auto_end=True)


def getUrlImpl(url):
    return _make_request(_opts_from_url(url, default_proto="http:"), auto_end=True)


def getUrlOptsImpl(url, opts):
    return _make_request(_opts_from_url(url, opts, default_proto="http:"), auto_end=True)


def getOptsImpl(opts):
    merged = {"protocol": "http:"}
    merged.update(opts or {})
    return _make_request(merged, auto_end=True)


def setMaxIdleHttpParsersImpl(_i):
    pass
