# pypurs: raw


def req(sr):
    return sr.req


def sendDateImpl(sr):
    return bool(sr.sendDate)


def setSendDateImpl(d, sr):
    sr.sendDate = bool(d)


def statusCodeImpl(sr):
    return int(sr.statusCode)


def setStatusCodeImpl(code, sr):
    sr.statusCode = int(code)


def statusMessageImpl(sr):
    return sr.statusMessage


def setStatusMessageImpl(msg, sr):
    sr.statusMessage = msg


def strictContentLengthImpl(sr):
    return bool(sr.strictContentLength)


def setStrictContentLengthImpl(b, sr):
    sr.strictContentLength = bool(b)


def writeEarlyHintsImpl(hints, sr):
    sr.writeEarlyHints(hints)


def writeEarlyHintsCbImpl(hints, cb, sr):
    sr.writeEarlyHintsCb(hints, cb)


def writeHeadImpl(code, sr):
    sr.writeHead(code)


def writeHeadMsgImpl(code, msg, sr):
    sr.writeHeadMsg(code, msg)


def writeHeadHeadersImpl(code, hdrs, sr):
    sr.writeHeadHeaders(code, hdrs)


def writeHeadMsgHeadersImpl(code, msg, hdrs, sr):
    sr.writeHeadMsgHeaders(code, msg, hdrs)


def writeProcessingImpl(sr):
    sr.writeProcessing()
