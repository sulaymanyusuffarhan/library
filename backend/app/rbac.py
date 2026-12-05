"""RBAC definitions: permission catalogue and the 15 system roles.

Permissions are stored in the DB and configurable; this module seeds them and
maps system roles to least-privilege permission sets. Super Administrator is
granted every codename programmatically so new permissions never silently
lock admins out (they still require an explicit grant for other roles).
"""
from __future__ import annotations

# (codename, description, module)
PERMISSIONS: list[tuple[str, str, str]] = [
    # Users & roles
    ("user.view", "View user accounts", "users"),
    ("user.create", "Create accounts", "users"),
    ("user.update", "Update accounts", "users"),
    ("user.suspend", "Suspend/reactivate accounts", "users"),
    ("role.assign", "Assign roles to users", "users"),
    # Content & catalogue
    ("content.view", "View all content incl. drafts", "content"),
    ("content.create", "Create content items", "content"),
    ("content.edit", "Edit content metadata", "content"),
    ("content.delete", "Delete content items", "content"),
    ("content.review", "Perform review stages (metadata/rights/technical)", "content"),
    ("content.approve", "Approve content (workflow approve stage)", "content"),
    ("content.publish", "Publish / unpublish / restrict content", "content"),
    ("collection.manage", "Manage collections and provenance", "content"),
    # Rights
    ("rights.view", "View rights records", "rights"),
    ("rights.manage", "Manage rights records and takedowns", "rights"),
    # Media & archive
    ("asset.view", "View media assets and jobs", "media"),
    ("asset.upload", "Upload media assets", "media"),
    ("asset.process", "Enqueue transcode/packaging jobs", "media"),
    ("asset.verify", "Run integrity verification", "media"),
    ("asset.delete", "Delete non-master media assets", "media"),
    ("digitisation.manage", "Register and manage digitisation records", "media"),
    # Live
    ("channel.manage", "Manage live channels, radio and schedules", "live"),
    # Commercial
    ("package.manage", "Manage packages and pricing", "billing"),
    ("subscription.manage", "Manage subscriptions", "billing"),
    ("transaction.view", "View transactions and revenue", "billing"),
    ("refund.process", "Process refunds", "billing"),
    ("ad.manage", "Manage advertising campaigns", "ads"),
    ("licensing.manage", "Manage licensing contracts", "licensing"),
    ("org.manage", "Manage institutional accounts", "licensing"),
    # Analytics & audit
    ("analytics.view", "View analytics dashboards", "analytics"),
    ("audit.view", "View audit logs", "analytics"),
    # System
    ("settings.manage", "Manage system configuration", "system"),
]

ALL_CODENAMES = [c for c, _, _ in PERMISSIONS]

# System roles (spec Part H) → permission codenames.
# Public Viewer / Premium Subscriber have no staff permissions by design;
# premium access is an entitlement (subscription), not a permission.
ROLE_PERMISSIONS: dict[str, list[str]] = {
    "super_admin": ALL_CODENAMES,
    "system_admin": [c for c in ALL_CODENAMES if c != "role.assign"],
    "archive_manager": [
        "content.view", "content.create", "content.edit", "content.delete", "content.review",
        "collection.manage", "rights.view", "rights.manage",
        "asset.view", "asset.upload", "asset.process", "asset.verify", "asset.delete",
        "digitisation.manage", "analytics.view",
    ],
    "digitisation_officer": [
        "content.view", "asset.view", "asset.upload", "asset.process", "digitisation.manage",
    ],
    "content_cataloguer": [
        "content.view", "content.create", "content.edit", "collection.manage",
        "asset.view", "rights.view",
    ],
    "rights_copyright_officer": ["content.view", "rights.view", "rights.manage"],
    "content_editor": ["content.view", "content.create", "content.edit", "content.review", "asset.view"],
    "publication_approver": ["content.view", "content.review", "content.approve", "content.publish", "rights.view", "asset.view"],
    "finance_officer": ["transaction.view", "refund.process", "package.manage", "subscription.manage", "analytics.view"],
    "advertising_manager": ["ad.manage", "analytics.view", "content.view"],
    "customer_support_officer": ["user.view", "transaction.view", "content.view"],
    "business_development_officer": ["licensing.manage", "org.manage", "analytics.view", "content.view"],
    "auditor": ["audit.view", "analytics.view", "transaction.view", "rights.view", "content.view"],
    "public_viewer": [],
    "premium_subscriber": [],
}

STAFF_ROLES = {r for r, perms in ROLE_PERMISSIONS.items() if perms}

ROLE_DESCRIPTIONS = {
    "super_admin": "Unrestricted access; role assignment reserved to this role.",
    "system_admin": "Operational administration of the platform.",
    "archive_manager": "Manages archive workflow, collections, rights and preservation.",
    "digitisation_officer": "Registers physical media and runs digitisation.",
    "content_cataloguer": "Captures and maintains bilingual catalogue metadata.",
    "rights_copyright_officer": "Determines and maintains rights status.",
    "content_editor": "Prepares and edits catalogue content.",
    "publication_approver": "Final approval and publication authority.",
    "finance_officer": "Transactions, refunds, packages and pricing.",
    "advertising_manager": "Campaigns, budgets and advertising performance.",
    "customer_support_officer": "Viewer support: account and transaction lookups.",
    "business_development_officer": "Licensing, sponsorships and institutional accounts.",
    "auditor": "Read-only audit and compliance visibility.",
    "public_viewer": "Registered free audience account.",
    "premium_subscriber": "Paid audience account (entitlement via subscription).",
}
