"""Reusable condition texts attached to permission decisions."""

from __future__ import annotations

KEEP_COPYRIGHT = (
    "Include the original copyright notice and the license text in all copies or "
    "substantial portions of the work."
)
NO_ENDORSEMENT = (
    "Do not use the names of the authors or contributors to endorse or promote "
    "derived products without written permission."
)
KEEP_NOTICE = "Retain the contents of any NOTICE file supplied with the work."
STATE_CHANGES = "State clearly in modified files that the files were changed."
ALTERED_SOURCE_MARK = (
    "Do not misrepresent the origin of the software, and mark altered versions as altered."
)
MPL_SOURCE_DISCLOSURE = (
    "Make the source code of MPL-covered files available when you distribute them."
)
MPL_FILE_COPLEFT = (
    "Keep MPL-covered files under MPL-2.0 and include the MPL notice; files you add "
    "may use other terms."
)
COPYLEFT_SOURCE = (
    "Provide the complete corresponding source code of the work and your modifications "
    "when you distribute it."
)
SAME_LICENSE = "License the work and derivative works under the same license."
NETWORK_COPYLEFT = (
    "If users interact with a modified version over a network, offer them its complete "
    "source code."
)
LGPL_LINKING_NOTICE = (
    "Give recipients the notice and license text required for linking with the LGPL "
    "library, and allow relinking with a modified library."
)
LGPL_SOURCE_DISCLOSURE = (
    "Make the source code of the LGPL-covered library, and your changes to it, "
    "available when you distribute it."
)
CC_ATTRIBUTION = (
    "Give appropriate credit, provide a link to the license, and indicate if changes "
    "were made."
)
SHARE_ALIKE = "Distribute adaptations under the same license."
EMBEDDING_SCOPE_LIMIT = "Apply this permission only to the embedding scope stated in the scope."

ALL_CONDITIONS = {
    name: value for name, value in list(globals().items()) if name.isupper()
}
