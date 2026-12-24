# pypurs: raw


def addTrailersImpl(trailers, om):
    om.addTrailers(trailers)


def appendHeaderImpl(name, value, om):
    om.appendHeader(name, value)


def appendHeadersImpl(name, values, om):
    om.appendHeaders(name, values)


def flushHeadersImpl(om):
    om.flushHeaders()


def getHeaderImpl(name, om):
    return om.getHeader(name)


def getHeaderNamesImpl(name, om):
    return om.getHeaderNames(name)


def getHeadersImpl(om):
    return om.getHeaders()


def hasHeaderImpl(name, msg):
    return bool(msg.hasHeader(name))


def headersSentImpl(om):
    return bool(om.headersSent())


def removeHeaderImpl(name, om):
    om.removeHeader(name)


def setHeaderImpl(name, value, om):
    om.setHeader(name, value)


def setHeaderArrImpl(name, value, om):
    om.setHeader(name, value)


def setTimeoutImpl(msecs, om):
    om.setTimeout(msecs)


def socketImpl(om):
    return om.socket
