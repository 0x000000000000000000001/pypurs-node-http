# pypurs: raw
import sys


def _helpers():
    return sys.modules["_pypurs_http_helpers"]


def createSecureServer():
    return _helpers()["get_http_server_cls"]()(None, secure=True)


def createSecureServerOptsImpl(opts):
    return _helpers()["get_http_server_cls"]()(opts, secure=True)


def requestStrImpl(url):
    h = _helpers()
    return h["make_request"](h["opts_from_url"](url, default_proto="https:"))


def requestStrOptsImpl(url, opts):
    h = _helpers()
    return h["make_request"](h["opts_from_url"](url, opts, default_proto="https:"))


def requestUrlImpl(url):
    h = _helpers()
    return h["make_request"](h["opts_from_url"](url, default_proto="https:"))


def requestUrlOptsImpl(url, opts):
    h = _helpers()
    return h["make_request"](h["opts_from_url"](url, opts, default_proto="https:"))


def requestOptsImpl(opts):
    merged = {"protocol": "https:"}
    merged.update(opts or {})
    return _helpers()["make_request"](merged)


def getStrImpl(url):
    h = _helpers()
    return h["make_request"](h["opts_from_url"](url, default_proto="https:"), auto_end=True)


def getStrOptsImpl(url, opts):
    h = _helpers()
    return h["make_request"](h["opts_from_url"](url, opts, default_proto="https:"), auto_end=True)


def getUrlImpl(url):
    h = _helpers()
    return h["make_request"](h["opts_from_url"](url, default_proto="https:"), auto_end=True)


def getUrlOptsImpl(url, opts):
    h = _helpers()
    return h["make_request"](h["opts_from_url"](url, opts, default_proto="https:"), auto_end=True)


def getOptsImpl(opts):
    merged = {"protocol": "https:"}
    merged.update(opts or {})
    return _helpers()["make_request"](merged, auto_end=True)
