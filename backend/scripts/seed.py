"""Development seed script.

SAFETY GUARDS (spec Part P):
- Refuses to run when APP_ENV=production.
- Creates only clearly-marked SYNTHETIC fixtures — never real TBC content,
  historical recordings, feeds, credentials, subscribers or revenue.
- Staff passwords are randomly generated and printed ONCE (never hardcoded,
  never committed, never logged to the database).

Usage:  cd backend && ../.venv/bin/python -m scripts.seed
"""
from __future__ import annotations

import datetime as dt
import os
import secrets
import sys

# ensure backend/ is on the path when run as a script
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import get_sessionmaker, init_db  # noqa: E402
from app.models import (Channel, Collection, ContentItem, ContentContributor, Contributor,
                        Language, Category, Package, PaymentProvider, RightRecord, Role,
                        RolePermission, Permission, ScheduleEntry, User, UserRole, utcnow)  # noqa: E402
from app.rbac import PERMISSIONS, ROLE_DESCRIPTIONS, ROLE_PERMISSIONS  # noqa: E402
from app.security import hash_password  # noqa: E402

DEMO_PASSWORD_ENV = "TBMAX_SEED_PASSWORD"  # nosec B105 - environment variable name, not a password


def main() -> None:
    settings = get_settings()
    if settings.is_production:
        print("REFUSED: seed data must never be created in production (APP_ENV=production).")
        sys.exit(1)

    init_db()
    Session = get_sessionmaker()
    db = Session()

    # ---- permissions & roles ----
    for codename, description, module in PERMISSIONS:
        if not db.execute(select(Permission).where(Permission.codename == codename)).scalars().first():
            db.add(Permission(codename=codename, description=description, module=module))
    db.commit()
    for role_name, codenames in ROLE_PERMISSIONS.items():
        role = db.execute(select(Role).where(Role.name == role_name)).scalars().first()
        if role is None:
            role = Role(name=role_name, description=ROLE_DESCRIPTIONS.get(role_name, ""), is_system=True)
            db.add(role)
            db.commit()
            db.refresh(role)
        existing = {rp.permission_id for rp in db.execute(select(RolePermission).where(RolePermission.role_id == role.id)).scalars()}
        for perm in db.execute(select(Permission).where(Permission.codename.in_(codenames))).scalars():
            if perm.id not in existing:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db.commit()

    # ---- taxonomies ----
    for code, name, name_en in (("sw", "Kiswahili", "Swahili"), ("en", "Kiingereza", "English")):
        if not db.execute(select(Language).where(Language.code == code)).scalars().first():
            db.add(Language(code=code, name=name, name_en=name_en))
    categories = [
        ("movie", "Filamu", "Movies"), ("tv_series", "Mfululizo wa TV", "TV Series"),
        ("documentary", "Rubani", "Documentaries"), ("news", "Habari", "News"),
        ("entertainment", "Burudani", "Entertainment"), ("sports", "Michezo", "Sports"),
        ("kids_education", "Watoto na Elimu", "Kids & Education"),
        ("classics", "TBC Classics", "TBC Classics"), ("historical_archive", "Kumbukumbu za Histori", "Historical Archives"),
    ]
    for slug, name_sw, name_en in categories:
        if not db.execute(select(Category).where(Category.slug == slug)).scalars().first():
            db.add(Category(slug=slug, name=name_en, name_sw=name_sw))
    db.commit()

    # ---- payment provider registry (sandbox only; real providers need credentials + approval) ----
    if not db.execute(select(PaymentProvider).where(PaymentProvider.key == "sandbox")).scalars().first():
        db.add(PaymentProvider(key="sandbox", name="Sandbox (test double)", adapter_key="sandbox",
                               is_sandbox=True, is_active=True, config={}))
    db.commit()

    # ---- packages (prices are placeholders for development only; production
    #      pricing is configured by Finance in the admin portal) ----
    packages = [
        ("free", "TBC MAX Free", "Free ad-supported access.", 0, "monthly", 1, {"access_types": ["free"]}),
        ("premium", "TBC MAX Premium", "Ad-free premium streaming.", 10000_00, "monthly", 2, {"access_types": ["free", "premium"]}),
        ("family", "TBC MAX Family", "Premium for the whole family.", 20000_00, "monthly", 5, {"access_types": ["free", "premium"]}),
        ("international", "TBC MAX International", "Premium plus international catalogue access.", 25000_00, "monthly", 3, {"access_types": ["free", "premium"]}),
        ("premium_annual", "TBC MAX Premium (Annual)", "Premium billed annually.", 100000_00, "annual", 2, {"access_types": ["free", "premium"]}),
        ("premium_weekly", "TBC MAX Premium (Weekly)", "Premium billed weekly.", 3000_00, "weekly", 2, {"access_types": ["free", "premium"]}),
        ("family_weekly", "TBC MAX Family (Weekly)", "Family premium billed weekly.", 5000_00, "weekly", 5, {"access_types": ["free", "premium"]}),
    ]
    for code, name, desc, price, cycle, devices, entitlements in packages:
        if not db.execute(select(Package).where(Package.code == code)).scalars().first():
            db.add(Package(code=code, name=name, description=desc + " [DEV FIXTURE PRICING]",
                           price_minor=price, currency="TZS", billing_cycle=cycle,
                           device_limit=devices, entitlements=entitlements, is_active=True))
    db.commit()

    # ---- channels (the six public stations listed by TBC; feeds are NEVER assumed) ----
    channels = [
        ("tbc1", "TBC 1", "tv", "TBC 1 — listed by TBC in the public station directory."),
        ("tbc2", "TBC 2", "tv", "TBC 2 — listed by TBC in the public station directory."),
        ("safari", "TBC Safari", "tv", "TBC Safari — listed by TBC in the public station directory."),
        ("tbc-taifa", "TBC Taifa", "tv", "TBC Taifa — listed by TBC in the public station directory."),
        ("bongofm", "Bongo FM", "radio", "Bongo FM — listed by TBC in the public station directory."),
        ("tbcintl", "TBC International", "tv", "TBC International — listed by TBC in the public station directory."),
    ]
    official_slugs = {slug for slug, _, _, _ in channels}
    for slug, name, kind, desc in channels:
        ch = db.execute(select(Channel).where(Channel.slug == slug)).scalars().first()
        desc = desc + " Authorised feed not configured — offline."
        if ch is None:
            db.add(Channel(name=name, slug=slug, kind=kind, description=desc, is_active=True,
                           hls_url="", stream_status="offline",
                           audio_bitrates=[64, 128, 192] if kind == "radio" else []))
        else:
            ch.name, ch.kind, ch.description, ch.is_active = name, kind, desc, True
            ch.audio_bitrates = [64, 128, 192] if kind == "radio" else []
            if not ch.hls_url:
                ch.stream_status = "offline"
    # Retire older development fixture stations so public lists match the TBC directory.
    for ch in db.execute(select(Channel).where(Channel.slug.notin_(official_slugs))).scalars().all():
        ch.is_active = False
        if "development" not in ch.description.lower() and "listed by TBC" not in ch.description:
            ch.description = "[Retired development fixture] " + ch.description
    db.commit()

    # ---- collections (synthetic, clearly marked) ----
    collections = [
        ("DEV-COL-001", "Development Collection: Independence Era (Fixture)", "1960-1975", "Legacy Archives Dept",
         "SYNTHETIC fixture collection used for development. Contains no real TBC holdings."),
        ("DEV-COL-002", "Development Collection: Natural History (Fixture)", "Contemporary", "Factual Dept",
         "SYNTHETIC fixture collection used for development."),
    ]
    for code, name, period, dept, prov in collections:
        if not db.execute(select(Collection).where(Collection.code == code)).scalars().first():
            db.add(Collection(code=code, name=name, historical_period=period, department=dept, provenance=prov))
    db.commit()

    # ---- users (random passwords, printed once) ----
    demo_password = os.environ.get(DEMO_PASSWORD_ENV)
    generated = []
    staff_specs = [
        ("super.admin@tbcmax.co.tz", "Super Administrator (dev)", ["super_admin"]),
        ("archive.manager@tbcmax.co.tz", "Archive Manager (dev)", ["archive_manager"]),
        ("rights.officer@tbcmax.co.tz", "Rights & Copyright Officer (dev)", ["rights_copyright_officer"]),
        ("publication.approver@tbcmax.co.tz", "Publication Approver (dev)", ["publication_approver"]),
        ("cataloguer@tbcmax.co.tz", "Content Cataloguer (dev)", ["content_cataloguer"]),
        ("finance@tbcmax.co.tz", "Finance Officer (dev)", ["finance_officer"]),
        ("auditor@tbcmax.co.tz", "Auditor (dev)", ["auditor"]),
        ("support@tbcmax.co.tz", "Customer Support (dev)", ["customer_support_officer"]),
        ("viewer@tbcmax.co.tz", "Public Viewer (dev)", ["public_viewer"]),
    ]
    role_by_name = {r.name: r for r in db.execute(select(Role)).scalars()}
    for email, full_name, role_names in staff_specs:
        user = db.execute(select(User).where(User.email == email)).scalars().first()
        if user is None:
            password = demo_password if demo_password else secrets.token_urlsafe(12) + "A7#"
            user = User(email=email, full_name=full_name, password_hash=hash_password(password),
                        is_staff=any(r in role_by_name and role_by_name[r].name not in ("public_viewer", "premium_subscriber") for r in role_names))
            db.add(user)
            db.flush()
            if not demo_password:
                generated.append((email, password))
        for rn in role_names:
            if rn in role_by_name and not db.execute(select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role_by_name[rn].id)).scalars().first():
                db.add(UserRole(user_id=user.id, role_id=role_by_name[rn].id))
    db.commit()

    # ---- synthetic catalogue fixtures (clearly marked; never real TBC content) ----
    fixtures = [
        # slug, title, title_sw, category, year, access, duration, featured, original, collection
        ("dev-sample-kilimanjaro-trails", "Kilimanjaro Trails (Development Sample)", "Njia za Kilimanjaro (Mfano wa Kimaandalizi)",
         "documentary", 2024, "free", 2700, True, False, "DEV-COL-002"),
        ("dev-sample-lake-victoria-history", "Lake Victoria: A Century of Records (Development Sample)",
         "Ziwa Victoria: Karne Moja ya Rekodi (Mfano wa Kimaandalizi)", "historical_archive", 1968, "free", 3300, True, False, "DEV-COL-001"),
        ("dev-sample-dar-city-stories", "Dar City Stories (Development Sample)", "Hadithi za Jiji la Dar (Mfano wa Kimaandalizi)",
         "tv_series", 2025, "premium", 1500, True, True, None),
        ("dev-sample-youth-forum", "Youth Forum Highlights (Development Sample)", "Mifano ya Jukwaa la Vijana (Mfano wa Kimaandalizi)",
         "entertainment", 2025, "free", 2400, False, False, None),
        ("dev-sample-match-review", "Match Review: Season Opener (Development Sample)", "Ukaguzi wa Mechi (Mfano wa Kimaandalizi)",
         "sports", 2025, "premium", 1800, False, False, None),
        ("dev-sample-science-kids", "Science for Kids (Development Sample)", "Sayansi kwa Watoto (Mfano wa Kimaandalizi)",
         "kids_education", 2024, "free", 1200, False, False, None),
        ("dev-sample-news-bulletin", "News Bulletin Archive Sample (Development Sample)", "Matangazo wa Habari — Rekodi (Mfano)",
         "news", 1995, "free", 900, False, False, "DEV-COL-001"),
        ("dev-sample-classic-drama", "Classic Drama Re-release (Development Sample)", "Kidrama cha Zamani (Mfano wa Kimaandalizi)",
         "classics", 1988, "ppv", 4200, False, False, None),
        ("dev-sample-draft-only", "Draft Only Item (Never Published Fixture)", "Kitu cha Rasimu Tu (Mfano)",
         "documentary", 2025, "free", 600, False, False, None),
        ("dev-sample-rights-pending", "Rights Pending Item (Publication Must Block Fixture)", "Kitu Cha Haki Inasubiriwa (Mfano)",
         "historical_archive", 1972, "free", 1800, False, False, "DEV-COL-001"),
    ]
    created_items = []
    for slug, title, title_sw, category, year, access, duration, featured, original, col_code in fixtures:
        item = db.execute(select(ContentItem).where(ContentItem.slug == slug)).scalars().first()
        if item is None:
            item = ContentItem(slug=slug, title=title, title_sw=title_sw, synopsis=(
                "SYNTHETIC development fixture. This item exists only to exercise the platform in development "
                "environments. It is not real TBC content and must never be published to production."),
                synopsis_sw="Mfano bandia wa kimaandalizi tu. Si maudhui halisi ya TBC.",
                category=category, year=year, duration_seconds=duration, language_code="sw",
                genres=["sample"], content_rating="PG", access_type=access, status="draft",
                is_tbc_original=original, is_featured=featured,
                collection_id=db.execute(select(Collection).where(Collection.code == col_code)).scalars().first().id if col_code else None,
                ppv_price_minor=5000_00 if access == "ppv" else None,
                ppv_window_hours=72)
            db.add(item)
            db.flush()
        created_items.append(item)
    db.commit()

    # contributors on one fixture
    sample = next((i for i in created_items if i.slug == "dev-sample-dar-city-stories"), None)
    if sample:
        contrib = db.execute(select(Contributor).where(Contributor.name == "Fixture Presenter (synthetic)")).scalars().first()
        if contrib is None:
            contrib = Contributor(name="Fixture Presenter (synthetic)", role_type="presenter",
                                  biography="Synthetic development fixture — not a real person.")
            db.add(contrib)
            db.flush()
        if not db.execute(select(ContentContributor).where(ContentContributor.content_id == sample.id,
                                                           ContentContributor.contributor_id == contrib.id)).scalars().first():
            db.add(ContentContributor(content_id=sample.id, contributor_id=contrib.id, credit="Host", role_type="presenter"))
    db.commit()

    # ---- synthetic EPG fixtures (clearly marked; never real TBC listings) ----
    from datetime import timedelta
    epg_existing = db.execute(select(ScheduleEntry)).scalars().first()
    if epg_existing is None:
        from datetime import date as _date
        today = utcnow().date()
        block_titles = [
            "[DEV fixture] Morning programme block", "[DEV fixture] Midday news fixture",
            "[DEV fixture] Afternoon magazine block", "[DEV fixture] Early evening news fixture",
            "[DEV fixture] Prime time fixture block", "[DEV fixture] Late night fixture block",
        ]
        stations = db.execute(select(Channel)).scalars().all()
        for ch in stations:
            base = dt.datetime(today.year, today.month, today.day, 0, 30)
            for day_offset in (0, 1):
                for i, title in enumerate(block_titles):
                    start = base + timedelta(days=day_offset, hours=3 * i + (2 if ch.kind == "radio" else 0))
                    end = start + timedelta(hours=3)
                    db.add(ScheduleEntry(channel_id=ch.id, title=title,
                                         description="Synthetic development fixture block — not a real broadcast.",
                                         start_at=start, end_at=end))
        db.commit()

    # ---- rights records + workflow state for fixtures ----
    # Everything publishable gets a TBC-owned rights record; the "rights pending"
    # fixture deliberately stays under_review so publication is blocked (tests rely on it).
    publishable = [i for i in created_items if i.slug not in ("dev-sample-draft-only", "dev-sample-rights-pending")]
    for item in publishable:
        rights = db.execute(select(RightRecord).where(RightRecord.content_id == item.id)).scalars().first()
        if rights is None:
            db.add(RightRecord(content_id=item.id, owner="Tanzania Broadcasting Corporation",
                               status="tbc_owned", territory="TZ", permitted_use=["streaming", "clips"],
                               commercial_use=False, notes="Synthetic development fixture rights record."))
        # drive workflow to published (rights records above clear the publication gate)
        if item.status == "draft":
            item.status = "published"
            item.published_at = utcnow()
    db.commit()

    db.close()
    print("Seed complete (development fixtures only).")
    if generated:
        print("\nGenerated staff passwords (shown ONCE — store securely, they are not recoverable):")
        for email, password in generated:
            print(f"  {email}: {password}")
        print(f"\nAlternatively set {DEMO_PASSWORD_ENV} before seeding to use a fixed dev password.")
    else:
        print(f"Used password from {DEMO_PASSWORD_ENV} for all seeded accounts.")


if __name__ == "__main__":
    main()
