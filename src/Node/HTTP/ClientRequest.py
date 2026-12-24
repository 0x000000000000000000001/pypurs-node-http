# pypurs: raw


def path(cr):
    return cr.path


def method(cr):
    return cr.method


def host(cr):
    return cr.host


def protocol(cr):
    return cr.protocol


def reusedSocket(cr):
    return bool(cr.reusedSocket)


def setNoDelayImpl(d, cr):
    cr.setNoDelay(d)


def setSocketKeepAliveImpl(b, ms, cr):
    cr.setSocketKeepAlive(b, ms)


def setTimeoutImpl(ms, cr):
    cr.setTimeout(ms)
