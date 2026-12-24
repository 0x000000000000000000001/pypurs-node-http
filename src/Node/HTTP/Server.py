# pypurs: raw


def bytesParsed(e):
    return getattr(e, "bytesParsed", 0)


def rawPacket(e):
    return getattr(e, "rawPacket", memoryview(bytearray()))


def closeAllConnectionsImpl(hs):
    hs.closeAllConnections()


def closeIdleConnectionsImpl(hs):
    hs.closeIdleConnections()


def headersTimeoutImpl(hs):
    return hs.headersTimeout


def setHeadersTimeoutImpl(tm, hs):
    hs.headersTimeout = tm


def maxHeadersCountImpl(hs):
    return hs.maxHeadersCount


def setMaxHeadersCountImpl(c, hs):
    hs.maxHeadersCount = c


def requestTimeoutImpl(hs):
    return hs.requestTimeout


def setRequestTimeoutImpl(tm, hs):
    hs.requestTimeout = tm


def maxRequestsPerSocketImpl(hs):
    return hs.maxRequestsPerSocket


def setMaxRequestsPerSocketImpl(c, hs):
    hs.maxRequestsPerSocket = c


def timeoutImpl(hs):
    return hs.timeout


def setTimeoutImpl(c, hs):
    hs.timeout = c


def keepAliveTimeoutImpl(hs):
    return hs.keepAliveTimeout


def setKeepAliveTimeoutImpl(tm, hs):
    hs.keepAliveTimeout = tm
