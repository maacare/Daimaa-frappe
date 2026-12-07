import json
from datetime import datetime, date
from werkzeug.wrappers import Response


class _DatetimeEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, (datetime, date)):
            return str(obj)
        return super().default(obj)


def api_response(success=True, message="Success", data=None, error_type=None, status_code=200):
    response_body = {
        "status": success,
        "message": message
    }
    response_body["data"] = data
    if not success:
        response_body["error_type"] = error_type

    return Response(json.dumps(response_body, cls=_DatetimeEncoder), status=status_code, content_type="application/json")


# Common API Status Codes & Messages
API_STATUS_CODES = {
    "SUCCESS": {
        "status": True,
        "message": "Request successful",
        "error_type": {},
        "status_code": 200
    },
    "INVALID_TOKEN": {
        "status": False,
        "message": "Invalid token format",
        "error_type": "Internal Server Error",
        "status_code": 400
    },
    "BAD_REQUEST": {
        "status": False,
        "message": "Bad request",
        "error_type": "Internal Server Error",
        "status_code": 400
    },
    "UNAUTHORIZED": {
        "status": False,
        "message": "Authentication failed",
        "error_type": "Internal Server Error",
        "status_code": 401
    },
    "MISSING": {
        "status": False,
        "message": "Missing Authorization Header",
        "error_type": "Internal Server Error",
        "status_code": 401
    },
    "INVALID_CREDENTIALS": {
        "status": False,
        "message": "Invalid API Key or Secret",
        "error_type": "Internal Server Error",
        "status_code": 401
    },
    "FORBIDDEN": {
        "status": False,
        "message": "Permission denied",
        "error_type": "Internal Server Error",
        "status_code": 403
    },
    "NOT_FOUND": {
        "status": False,
        "message": "Resource not found",
        "error_type": "Internal Server Error",
        "status_code": 404
    },
    "SERVER_ERROR": {
        "status": False,
        "message": "Internal server error",
        "error_type": "Internal Server Error",
        "status_code": 500
    }
}
