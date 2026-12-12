"""Orchestration for the ingestion pipeline."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import logging
from typing import Dict, Any, List, Optional

from content_creation.collectors.rss import RSSCollector
from content_creation.models.topic import TopicItem
from content_creation.storage.local import LocalStorage

logger = logging.getLogger(__name__)

DEFAULT_FEED_FETCH_TIMEOUT_SECONDS = 20.0


class IngestionEngine:
    """Orchestrates the full ingestion pipeline."""

    def __init__(self, config: Dict[str, Any], storage: LocalStorage):
        """Initialize with configuration and storage.
        
        Args:
            config: Full application configuration dictionary.
            storage: LocalStorage instance for persistence.
        """
        self.config = config
        self.storage = storage

    def get_collectors(self, source_filter: Optional[str] = None):
        """Initialize collectors based on configuration."""
        collectors = []
        feeds = self.config.get("feeds", [])
        
        for feed_config in feeds:
            if not feed_config.get("enabled", True):
                continue
                
            if source_filter and feed_config.get("source") != source_filter and feed_config.get("id") != source_filter:
                continue
                
            # For Week 1, we only have RSSCollector
            collectors.append(RSSCollector(feed_config))
            
        return collectors

    def run(
        self,
        source_filter: Optional[str] = None,
        fetch_timeout_seconds: float = DEFAULT_FEED_FETCH_TIMEOUT_SECONDS,
    ) -> List[TopicItem]:
        """Run the ingestion pipeline, fetching enabled feeds concurrently with a per-feed timeout."""
        collectors = self.get_collectors(source_filter)
        all_new_items: List[TopicItem] = []
        if not collectors:
            return all_new_items

        # Fetch feeds concurrently so one slow/stalled upstream RSS server cannot
        # push the synchronous /topics/fetch route past cloud proxy timeouts.
        # Use shutdown(wait=False) so a timed-out socket thread does not block return.
        raw_results: Dict[int, Any] = {}
        executor = ThreadPoolExecutor(max_workers=min(len(collectors), 4))
        try:
            futures = {
                idx: executor.submit(collector.fetch)
                for idx, collector in enumerate(collectors)
            }
            for idx, collector in enumerate(collectors):
                logger.info(f"Starting collection for source: {collector.source_id}")
                try:
                    raw_results[idx] = futures[idx].result(timeout=fetch_timeout_seconds)
                except FuturesTimeoutError:
                    logger.warning(
                        f"Timed out fetching {collector.source_id} after {fetch_timeout_seconds:.0f}s"
                    )
                except Exception as e:
                    logger.error(
                        f"Failed collection for {collector.source_id}: {e}",
                        exc_info=True,
                    )
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        for idx, collector in enumerate(collectors):
            if idx not in raw_results:
                continue
            try:
                raw_data = raw_results[idx]
                self.storage.save_raw(collector.source_id, raw_data)

                # Parse and normalize
                records = collector.parse(raw_data)
                logger.info(f"Fetched {len(records)} records from {collector.source_id}")

                new_count = 0
                duplicate_count = 0

                for record in records:
                    item = collector.normalize(record)

                    # Deduplication
                    if self.storage.exists(item.id):
                        duplicate_count += 1
                        continue

                    # Save staged item
                    try:
                        self.storage.save_staged(item)
                        all_new_items.append(item)
                        new_count += 1
                    except FileExistsError:
                        logger.debug(
                            f"Item {item.id} was saved by another process, skipping."
                        )
                        duplicate_count += 1
                        continue

                logger.info(
                    f"Completed {collector.source_id}: {new_count} new, {duplicate_count} duplicates."
                )

            except Exception as e:
                logger.error(
                    f"Failed collection for {collector.source_id}: {e}", exc_info=True
                )

        return all_new_items
