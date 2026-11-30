
from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict, model_validator


# --------------------------------------------------
# 1. Enumerations
# --------------------------------------------------

class Intent(str, Enum):
    ORDER = "order"
    STATUS = "status"
    COMPLAINT = "complaint"
    RETURN = "return"
    OTHER = "other"


class Urgency(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Unit(str, Enum):
    PIECES = "pieces"
    BOXES = "boxes"
    CARTONS = "cartons"
    SETS = "sets"
    METERS = "meters"
    KILOGRAMS = "kilograms"
    LITERS = "liters"


# --------------------------------------------------
# 2. Customer information
# --------------------------------------------------

class Customer(BaseModel):
    name: Optional[str] = None
    company: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    customer_id: Optional[str] = None


# --------------------------------------------------
# 3. Order line item
# --------------------------------------------------

class LineItem(BaseModel):
    sku: Optional[str] = None
    description: Optional[str] = None
    quantity: float = Field(gt=0)
    unit: Unit

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_product_identifier(self):
        if not self.sku and not self.description:
            raise ValueError(
                "At least one of SKU or description must be provided."
            )
        return self


# --------------------------------------------------
# 4. Main OrderRequest schema
# --------------------------------------------------

class OrderRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    customer: Customer

    intent: Intent

    line_items: list[LineItem] = Field(default_factory=list)

    requested_date: Optional[date] = None

    urgency: Urgency = Urgency.MEDIUM

    confidence: float = Field(ge=0, le=1)

    # Additional request information
    order_reference: Optional[str] = None

    delivery_address: Optional[str] = None

    shipping_method: Optional[str] = None

    payment_terms: Optional[str] = None

    currency: Optional[str] = None

    special_instructions: Optional[str] = None

    # Useful for status, complaint and return requests
    existing_order_id: Optional[str] = None

    complaint_details: Optional[str] = None

    return_reason: Optional[str] = None

    # Track whether human review is needed
    requires_human_review: bool = False

    clarification_needed: bool = False

    clarification_questions: list[str] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_request(self):

        if self.intent == Intent.ORDER and not self.line_items:
            raise ValueError(
                "An order request must contain at least one line item."
            )

        if self.clarification_needed and not self.clarification_questions:
            raise ValueError(
                "Clarification questions must be provided "
                "when clarification is needed."
            )

        return self


# print(OrderRequest.model_json_schema())
# {'$defs': {'Customer': {'properties': {'name': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Name'}, 'company': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Company'}, 'email': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Email'}, 'phone': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Phone'}, 'customer_id': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Customer Id'}}, 'title': 'Customer', 'type': 'object'}, 'Intent': {'enum': ['order', 'status', 'complaint', 'return', 'other'], 'title': 'Intent', 'type': 'string'}, 'LineItem': {'additionalProperties': False, 'properties': {'sku': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Sku'}, 'description': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Description'}, 'quantity': {'exclusiveMinimum': 0, 'title': 'Quantity', 'type': 'number'}, 'unit': {'$ref': '#/$defs/Unit'}}, 'required': ['quantity', 'unit'], 'title': 'LineItem', 'type': 'object'}, 'Unit': {'enum': ['pieces', 'boxes', 'cartons', 'sets', 'meters', 'kilograms', 'liters'], 'title': 'Unit', 'type': 'string'}, 'Urgency': {'enum': ['low', 'medium', 'high', 'critical'], 'title': 'Urgency', 'type': 'string'}}, 'additionalProperties': False, 'properties': {'customer': {'$ref': '#/$defs/Customer'}, 'intent': {'$ref': '#/$defs/Intent'}, 'line_items': {'items': {'$ref': '#/$defs/LineItem'}, 'title': 'Line Items', 'type': 'array'}, 'requested_date': {'anyOf': [{'format': 'date', 'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Requested Date'}, 'urgency': {'$ref': '#/$defs/Urgency', 'default': 'medium'}, 'confidence': {'maximum': 1, 'minimum': 0, 'title': 'Confidence', 'type': 'number'}, 'order_reference': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Order Reference'}, 'delivery_address': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Delivery Address'}, 'shipping_method': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Shipping Method'}, 'payment_terms': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Payment Terms'}, 'currency': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Currency'}, 'special_instructions': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Special Instructions'}, 'existing_order_id': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Existing Order Id'}, 'complaint_details': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Complaint Details'}, 'return_reason': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Return Reason'}, 'requires_human_review': {'default': False, 'title': 'Requires Human Review', 'type': 'boolean'}, 'clarification_needed': {'default': False, 'title': 'Clarification Needed', 'type': 'boolean'}, 'clarification_questions': {'items': {'type': 'string'}, 'title': 'Clarification Questions', 'type': 'array'}}, 'required': ['customer', 'intent', 'confidence'], 'title': 'OrderRequest', 'type': 'object'}
