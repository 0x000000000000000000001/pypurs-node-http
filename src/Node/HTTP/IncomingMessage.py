# pypurs: raw


def completeImpl(im):
    return bool(im.complete)


def headersImpl(im):
    return im.headers


def headersDistinct(im):
    return im.headersDistinct


def httpVersion(im):
    return im.httpVersion


def method(im):
    return im.method


def rawHeaders(im):
    return im.rawHeaders


def rawTrailersImpl(im):
    return im.rawTrailers


def socketImpl(im):
    return im.socket


def statusCode(im):
    return int(im.statusCode)


def statusMessage(im):
    return im.statusMessage


def trailersImpl(im):
    return im.trailers


def trailersDistinctImpl(im):
    return im.trailersDistinct


def url(im):
    return im.url
