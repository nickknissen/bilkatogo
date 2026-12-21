from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any

from .client import BilkaToGoClient
from .const import REQUEST_TIMEOUT_SECONDS
from .exceptions import (
    BilkaBusyError,
    BilkaToGoError,
    BilkaUnreachableError,
    CartChangeRejectedError,
    InvalidCredentialsError,
    NoHomeAddressError,
    NoPickupPointError,
    OrderNotFoundError,
    PickupSlotUnavailableError,
    UnexpectedResponseError,
    UnknownCategoryError,
    UnknownPickupPointError,
    UnknownRecipeError,
    WebsiteChangedError,
)
from .models import (
    AvailablePickupSlot,
    Cart,
    CartChange,
    CartChanges,
    CartChangeStatus,
    CartLine,
    ChosenPickupSlot,
    DeliveryChange,
    HomeAddress,
    MissingItem,
    Offer,
    Order,
    OrderDetails,
    OrderHistory,
    OrderLine,
    OrderStatus,
    PickupCode,
    PickupPoint,
    PickupSlot,
    PickupSlots,
    Product,
    Recipe,
    RecipeDetails,
    RecipeSection,
    SearchSort,
    SlotAvailability,
    Substitution,
    UnconfirmedKind,
    UnconfirmedShape,
)
from .token_storage import FileTokenStorage, TokenStorage

if TYPE_CHECKING:
    from .recipes import RecipeReader

try:
    __version__ = version("bilkatogo")
except PackageNotFoundError:
    __version__ = "0.0.0"


def __getattr__(name: str) -> Any:
    # The recipes module stays apart (ADR 0007): it is loaded when it is asked for, not
    # with the package.
    if name == "RecipeReader":
        from .recipes import RecipeReader

        return RecipeReader
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AvailablePickupSlot",
    "BilkaBusyError",
    "BilkaToGoClient",
    "BilkaToGoError",
    "BilkaUnreachableError",
    "Cart",
    "CartChange",
    "CartChangeRejectedError",
    "CartChangeStatus",
    "CartChanges",
    "CartLine",
    "ChosenPickupSlot",
    "DeliveryChange",
    "FileTokenStorage",
    "HomeAddress",
    "InvalidCredentialsError",
    "MissingItem",
    "NoHomeAddressError",
    "NoPickupPointError",
    "Offer",
    "Order",
    "OrderDetails",
    "OrderHistory",
    "OrderLine",
    "OrderNotFoundError",
    "OrderStatus",
    "PickupCode",
    "PickupPoint",
    "PickupSlot",
    "PickupSlotUnavailableError",
    "PickupSlots",
    "Product",
    "Recipe",
    "RecipeDetails",
    "RecipeReader",
    "RecipeSection",
    "REQUEST_TIMEOUT_SECONDS",
    "SearchSort",
    "SlotAvailability",
    "Substitution",
    "TokenStorage",
    "UnconfirmedKind",
    "UnconfirmedShape",
    "UnexpectedResponseError",
    "UnknownCategoryError",
    "UnknownPickupPointError",
    "UnknownRecipeError",
    "WebsiteChangedError",
    "__version__",
]
