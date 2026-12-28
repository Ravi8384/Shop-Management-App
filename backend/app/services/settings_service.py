from uuid import UUID

from sqlalchemy.orm import Session

from app.models.auth import ShopSetting
from app.schemas.operations import ShopSettingsIn
from app.services.common import audit, get_settings


def save_settings(db: Session, data: ShopSettingsIn, user_id: UUID | None) -> dict:
    for key, value in data.model_dump(mode="json").items():
        row = db.get(ShopSetting, key)
        if row is None:
            db.add(ShopSetting(key=key, value=str(value)))
        else:
            row.value = str(value)
    # Negative stock stays disabled in the basic version; this value is fixed.
    row = db.get(ShopSetting, "allow_negative_stock")
    if row is None:
        db.add(ShopSetting(key="allow_negative_stock", value="false"))
    else:
        row.value = "false"
    audit(db, user_id, "update", "settings", "shop", {"keys": sorted(data.model_dump().keys())})
    db.commit()
    return get_settings(db)
