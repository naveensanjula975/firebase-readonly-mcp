class ServiceError(Exception):
    """Only constant, public error codes cross the transport boundary."""

    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


class Forbidden(ServiceError):
    def __init__(self) -> None:
        super().__init__(403, "access_denied")


class InvalidQuery(ServiceError):
    def __init__(self) -> None:
        super().__init__(422, "invalid_query")
