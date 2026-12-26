"""Which features a person has. Whoever runs Recoup turns them on and off in WorkOS, without a deploy."""

import logging

from workos import WorkOSClient, WorkOSError

from .constants import Feature

logger = logging.getLogger("recoup.features")


class WorkOSFeatures:
    def __init__(self, client: WorkOSClient) -> None:
        self.flags = client.create_feature_flags_runtime_client()

    def for_person(self, user_id: str) -> frozenset[Feature]:
        """A feature without a flag in WorkOS is on. If WorkOS doesn't answer, everything with a flag is off."""
        try:
            self.flags.refresh()  # its background polling would stop whenever a serverless function sleeps
        except WorkOSError:
            logger.warning("couldn't look up feature flags; running without those features", exc_info=True)
            return frozenset()
        return frozenset(feature for feature in Feature if self.flags.is_enabled(feature.value, {"user": user_id}, default=True))
