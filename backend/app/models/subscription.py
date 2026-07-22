"""SubscriptionPreference model (Section 6). Created empty (no sectors) at
registration (Section 7.0); UC-6 (Phase 6) wires up update_sectors() behind
a real endpoint.
"""
from __future__ import annotations

from sqlalchemy import ARRAY, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.enums import DeliveryMethod, Sector


class SubscriptionPreference(Base):
    __tablename__ = "subscription_preferences"

    preference_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)
    sectors: Mapped[list[str]] = mapped_column(ARRAY(String(20)), nullable=False, default=list)
    # See account.py docstring re: delivery_method appearing on both classes.
    delivery_method: Mapped[DeliveryMethod] = mapped_column(
        String(10), nullable=False, default=DeliveryMethod.EMAIL.value, server_default=DeliveryMethod.EMAIL.value
    )

    user: Mapped["User"] = relationship(back_populates="subscription")  # noqa: F821

    def get_sectors(self) -> list[Sector]:
        return [Sector(s) for s in self.sectors]

    def update_sectors(self, sectors: list[Sector]) -> None:
        """Phase 6 (UC-6) wires this up behind a real endpoint."""
        self.sectors = [s.value for s in sectors]
