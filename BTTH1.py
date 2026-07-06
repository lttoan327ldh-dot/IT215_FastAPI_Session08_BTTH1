from datetime import datetime
from typing import Any, List, Optional

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

app = FastAPI(title="Logistics Partner Delivery Progress API")

# ------------------------------------------------------------------
# In-memory data
# ------------------------------------------------------------------

carriers: List[dict] = [
    {"id": 1, "code": "GHN", "name": "Giao Hang Nhanh", "max_weight_capacity": 5000, "status": "ACTIVE"},
    {"id": 2, "code": "GHTK", "name": "Giao Hang Tiet Kiem", "max_weight_capacity": 3000, "status": "ACTIVE"},
    {"id": 3, "code": "VTP", "name": "Viettel Post", "max_weight_capacity": 10000, "status": "SUSPENDED"},
]

shipments: List[dict] = [
    {
        "id": 1,
        "carrier_id": 1,
        "order_reference": "ORD-2026-001",
        "total_weight": 4200,
        "dispatch_date": "2026-07-01",
        "shift": "MORNING",
    }
]

VALID_CARRIER_STATUS = {"ACTIVE", "INACTIVE", "SUSPENDED"}
VALID_SHIFTS = {"MORNING", "AFTERNOON", "NIGHT"}


def next_id(items: List[dict]) -> int:
    return (max((i["id"] for i in items), default=0)) + 1


# ------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------

class Carrier(BaseModel):
    id: int
    code: str
    name: str
    max_weight_capacity: int
    status: str


class CarrierCreate(BaseModel):
    code: str
    name: str
    max_weight_capacity: int
    status: str = "ACTIVE"

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if v is None or len(v.strip()) < 3:
            raise ValueError("name không được rỗng và phải có độ dài tối thiểu 3 ký tự.")
        return v

    @field_validator("code")
    @classmethod
    def validate_code(cls, v: str) -> str:
        if v is None or len(v.strip()) == 0:
            raise ValueError("code không được để rỗng.")
        return v

    @field_validator("max_weight_capacity")
    @classmethod
    def validate_capacity(cls, v: int) -> int:
        if v is None or v <= 0:
            raise ValueError("max_weight_capacity phải là số nguyên lớn hơn 0.")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        if v not in VALID_CARRIER_STATUS:
            raise ValueError(f"status chỉ được nhận một trong các giá trị: {', '.join(VALID_CARRIER_STATUS)}.")
        return v


class CarrierUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    max_weight_capacity: Optional[int] = None
    status: Optional[str] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and len(v.strip()) < 3:
            raise ValueError("name không được rỗng và phải có độ dài tối thiểu 3 ký tự.")
        return v

    @field_validator("code")
    @classmethod
    def validate_code(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and len(v.strip()) == 0:
            raise ValueError("code không được để rỗng.")
        return v

    @field_validator("max_weight_capacity")
    @classmethod
    def validate_capacity(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v <= 0:
            raise ValueError("max_weight_capacity phải là số nguyên lớn hơn 0.")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_CARRIER_STATUS:
            raise ValueError(f"status chỉ được nhận một trong các giá trị: {', '.join(VALID_CARRIER_STATUS)}.")
        return v


class Shipment(BaseModel):
    id: int
    carrier_id: int
    order_reference: str
    total_weight: int
    dispatch_date: str
    shift: str


class ShipmentCreate(BaseModel):
    carrier_id: int
    order_reference: str
    total_weight: int
    dispatch_date: str
    shift: str

    @field_validator("total_weight")
    @classmethod
    def validate_weight(cls, v: int) -> int:
        if v is None or v <= 0:
            raise ValueError("total_weight phải lớn hơn 0.")
        return v

    @field_validator("shift")
    @classmethod
    def validate_shift(cls, v: str) -> str:
        if v not in VALID_SHIFTS:
            raise ValueError(f"shift chỉ được nhận một trong các giá trị: {', '.join(VALID_SHIFTS)}.")
        return v

    @field_validator("order_reference")
    @classmethod
    def validate_order_reference(cls, v: str) -> str:
        if v is None or len(v.strip()) == 0:
            raise ValueError("order_reference không được để rỗng.")
        return v

    @field_validator("dispatch_date")
    @classmethod
    def validate_dispatch_date(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except (ValueError, TypeError):
            raise ValueError("dispatch_date phải có định dạng YYYY-MM-DD.")
        return v


class APIResponseModel(BaseModel):
    status: str
    message: str
    data: Optional[Any] = None
    error: Optional[str] = None
    timestamp: str
    path: str


def create_response(status: str, message: str, path: str, data: Any = None, error: Optional[str] = None):
    return {
        "status": status,
        "message": message,
        "data": data,
        "error": error,
        "timestamp": datetime.now().isoformat(),
        "path": path,
    }


# ------------------------------------------------------------------
# Exception handlers
# ------------------------------------------------------------------

@app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException):
    body = create_response(
        status="fail",
        message="Yêu cầu không thể thực hiện.",
        path=request.url.path,
        data=None,
        error=exc.detail,
    )
    return JSONResponse(status_code=exc.status_code, content=body)


from fastapi.exceptions import RequestValidationError


@app.exception_handler(RequestValidationError)
def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = "; ".join(err.get("msg", "Dữ liệu không hợp lệ.") for err in exc.errors())
    body = create_response(
        status="fail",
        message="Dữ liệu đầu vào không hợp lệ.",
        path=request.url.path,
        data=None,
        error=errors,
    )
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content=body)


# ------------------------------------------------------------------
# Carrier endpoints
# ------------------------------------------------------------------

@app.post(
    "/carriers",
    tags=["Carriers"],
    status_code=status.HTTP_201_CREATED,
    response_model=APIResponseModel,
)
def create_carrier(payload: CarrierCreate, request: Request):
    if any(c["code"].lower() == payload.code.lower() for c in carriers):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"code '{payload.code}' đã tồn tại trong hệ thống.",
        )

    new_carrier = {
        "id": next_id(carriers),
        "code": payload.code,
        "name": payload.name,
        "max_weight_capacity": payload.max_weight_capacity,
        "status": payload.status,
    }
    carriers.append(new_carrier)

    return create_response(
        status="success",
        message="Thêm mới đối tác vận chuyển thành công.",
        path=request.url.path,
        data=Carrier(**new_carrier),
    )


@app.get(
    "/carriers",
    tags=["Carriers"],
    status_code=status.HTTP_200_OK,
    response_model=APIResponseModel,
)
def get_carriers(
    request: Request,
    keyword: Optional[str] = None,
    status_filter: Optional[str] = None,
    min_weight: Optional[int] = None,
):
    # Note: query param is "status" per spec, but "status" shadows builtin name here,
    # so it's bound below via Request query_params to avoid confusion.
    status_param = request.query_params.get("status")

    result = carriers

    if keyword:
        kw = keyword.lower()
        result = [c for c in result if kw in c["code"].lower() or kw in c["name"].lower()]

    if status_param:
        result = [c for c in result if c["status"] == status_param]

    if min_weight is not None:
        result = [c for c in result if c["max_weight_capacity"] >= min_weight]

    data = [Carrier(**c) for c in result]

    return create_response(
        status="success",
        message="Lấy thành công danh sách đối tác vận chuyển.",
        path=request.url.path,
        data=data,
    )


@app.get(
    "/carriers/{carrier_id}",
    tags=["Carriers"],
    status_code=status.HTTP_200_OK,
    response_model=APIResponseModel,
)
def get_carrier(carrier_id: int, request: Request):
    for c in carriers:
        if c["id"] == carrier_id:
            return create_response(
                status="success",
                message=f"Lấy thành công đối tác vận chuyển có mã {carrier_id}.",
                path=request.url.path,
                data=Carrier(**c),
            )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Carrier not found",
    )


@app.put(
    "/carriers/{carrier_id}",
    tags=["Carriers"],
    status_code=status.HTTP_200_OK,
    response_model=APIResponseModel,
)
def update_carrier(carrier_id: int, payload: CarrierUpdate, request: Request):
    carrier = next((c for c in carriers if c["id"] == carrier_id), None)
    if carrier is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Carrier not found",
        )

    if payload.code is not None:
        if any(c["code"].lower() == payload.code.lower() and c["id"] != carrier_id for c in carriers):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"code '{payload.code}' đã tồn tại trong hệ thống.",
            )
        carrier["code"] = payload.code

    if payload.name is not None:
        carrier["name"] = payload.name

    if payload.max_weight_capacity is not None:
        carrier["max_weight_capacity"] = payload.max_weight_capacity

    if payload.status is not None:
        carrier["status"] = payload.status

    return create_response(
        status="success",
        message=f"Cập nhật thành công đối tác vận chuyển có mã {carrier_id}.",
        path=request.url.path,
        data=Carrier(**carrier),
    )


@app.delete(
    "/carriers/{carrier_id}",
    tags=["Carriers"],
    status_code=status.HTTP_200_OK,
    response_model=APIResponseModel,
)
def delete_carrier(carrier_id: int, request: Request):
    carrier = next((c for c in carriers if c["id"] == carrier_id), None)
    if carrier is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Carrier not found",
        )

    carriers.remove(carrier)

    return create_response(
        status="success",
        message=f"Xóa thành công đối tác vận chuyển có mã {carrier_id}.",
        path=request.url.path,
        data=None,
    )


# ------------------------------------------------------------------
# Shipment endpoints
# ------------------------------------------------------------------

@app.post(
    "/shipments",
    tags=["Shipments"],
    status_code=status.HTTP_201_CREATED,
    response_model=APIResponseModel,
)
def create_shipment(payload: ShipmentCreate, request: Request):
    carrier = next((c for c in carriers if c["id"] == payload.carrier_id), None)

    if carrier is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Carrier not found",
        )

    if carrier["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Đối tác vận chuyển '{carrier['code']}' hiện không ở trạng thái ACTIVE.",
        )

    if payload.total_weight > carrier["max_weight_capacity"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Khối lượng chuyến hàng ({payload.total_weight}) vượt quá năng lực vận chuyển "
                f"tối đa của đối tác ({carrier['max_weight_capacity']})."
            ),
        )

    duplicated = any(
        s["carrier_id"] == payload.carrier_id
        and s["dispatch_date"] == payload.dispatch_date
        and s["shift"] == payload.shift
        for s in shipments
    )
    if duplicated:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Đối tác vận chuyển '{carrier['code']}' đã có chuyến hàng vào ngày "
                f"{payload.dispatch_date} ca {payload.shift}."
            ),
        )

    new_shipment = {
        "id": next_id(shipments),
        "carrier_id": payload.carrier_id,
        "order_reference": payload.order_reference,
        "total_weight": payload.total_weight,
        "dispatch_date": payload.dispatch_date,
        "shift": payload.shift,
    }
    shipments.append(new_shipment)

    return create_response(
        status="success",
        message="Khởi tạo chuyến giao hàng thành công.",
        path=request.url.path,
        data=Shipment(**new_shipment),
    )


@app.get(
    "/shipments",
    tags=["Shipments"],
    status_code=status.HTTP_200_OK,
    response_model=APIResponseModel,
)
def get_shipments(request: Request):
    data = [Shipment(**s) for s in shipments]

    return create_response(
        status="success",
        message="Lấy thành công toàn bộ danh sách các chuyến giao hàng.",
        path=request.url.path,
        data=data,
    )