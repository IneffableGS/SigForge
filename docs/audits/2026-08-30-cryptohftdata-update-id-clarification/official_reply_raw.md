# Official Reply — Raw Capture (verbatim)

> This file preserves the official reply **verbatim** (no rewriting, no
> paraphrase inside the quoted block). Metadata is recorded separately below.

## Metadata

* Sender: CryptoHFTData Support
* Channel: contact email (`ineffable_gs@qq.com`), relayed to the SigForge
  Codex session by the user on 2026-08-30.
* Reply receipt timestamp: **2026-08-30** (exact UTC receipt time not supplied
  by the user; not fabricated).
* Reply to: M2-C support submission (subject "Update-ID semantics in
  binance_futures orderbook hourly parquet (need official field definitions /
  completeness guarantee)", submitted 2026-08-29T17:33:08Z).
* Pinned SDK/version context: CryptoHFTData SDK 0.7.0, dataset
  `binance_futures` orderbook hourly parquet; sample files 2026-08-28 h11/h12
  for AVAXUSDT, NEARUSDT, UNIUSDT, ADAUSDT, LINKUSDT.

---

## Raw email content

> Thank you for the detailed report. We reviewed our collector and postprocessing implementation, Binance’s USD-M Futures depth semantics, and the actual 2026-08-28 hour 11 and hour 12 files for AVAXUSDT, NEARUSDT, UNIUSDT, ADAUSDT, and LINKUSDT.
>
> The main conclusion is that Binance Futures continuity is defined by the pu-to-u chain. It does not require U == pu + 1.
>
> **Q1. What are the official definitions of the update-ID fields?**
>
> For ordinary Binance Futures depth updates, our columns map directly to Binance’s native fields:
>
> - first_update_id = Binance U: first update ID represented by the event
> - final_update_id = Binance u: final update ID represented by the event
> - prev_final_update_id = Binance pu: final update ID of the preceding stream event for that symbol
> - last_update_id = Binance snapshot lastUpdateId: the latest update incorporated into the snapshot
>
> There is no renumbering of U, u, or pu in normal update rows.
>
> For normalized snapshot rows, we also place the snapshot cursor in final_update_id to make ordering and replay consistent across our normalized schema. Snapshot final_update_id is therefore an alias of last_update_id, not a separate Binance snapshot field.
>
> Some hour-start snapshots are locally generated hourly checkpoints. In those rows, last_update_id is the final accepted Binance u from the preceding hour.
>
> **Q2. Why can final_update_id - first_update_id + 1 greatly exceed the number of level rows?**
>
> The update IDs are not allocated one-for-one to the flattened price-level rows.
>
> Our postprocessor does not combine multiple Binance WebSocket events or remap their IDs. It takes one native Binance event and emits:
>
> - one Parquet row for every entry in its b array; and
> - one Parquet row for every entry in its a array.
>
> All rows from that event repeat the same U, u, and pu.
>
> The large ranges are therefore native Binance behavior, not provider ID remapping, provider-side batching, or per-level-position allocation by us. The current feed appears to use a broad/shared update-ID domain, while each symbol receives only its relevant events. Binance also publishes absolute final quantities, so multiple internal changes to the same price level need not produce multiple distinct output rows.
>
> Binance does not document its low-level ID allocator sufficiently for us to confirm whether every integer corresponds to an internal order mutation, transaction, or another internal unit. The range must not be interpreted as the number of emitted price-level updates.
>
> **Q3. What event-to-event relationship is required? Should U == pu + 1 hold?**
>
> No. U == pu + 1 is not the Binance Futures continuity rule and should not be used for gap detection.
>
> Once replay is anchored, the required relationship is:
>
> current.prev_final_update_id == previous.final_update_id
>
> In Binance field names:
>
> current.pu == previous.u
>
> The current event’s final_update_id should also advance beyond the previous accepted final ID.
>
> Therefore:
>
> - A jump between the previous u and the next U does not indicate loss when pu still equals the previous u.
> - A mismatch between the current pu and the previous event’s u is the meaningful stream gap.
> - The same check should be performed across hourly files.
>
> Because one Binance event is flattened into several Parquet rows with repeated IDs, consumers should group adjacent rows with the same event metadata before checking continuity.
>
> In the files we checked, every event-to-event pu link was valid. The hour 11 final u also exactly matched the hour 12 first pu for all five symbols. The hour-boundary match therefore means that the Binance stream-event chain continues across those files.
>
> **Q4. Does the dataset capture the complete Binance diff-depth stream without filtering, deduplication, or batching?**
>
> The precise answer is that this is a normalized, sequence-validated replay dataset, not a byte-for-byte archive of every raw WebSocket frame.
>
> The collector subscribes to Binance’s full per-symbol diff-depth stream:
>
> <symbol>@depth@0ms
>
> It does not subscribe to a top-5, top-10, or top-20 partial-depth channel.
>
> During normal synchronized operation, each accepted Binance event remains a separate event, and every b and a entry in that event is emitted. We do not combine distinct Binance depth events.
>
> There are intentional replay-safety transformations:
>
> - Updates are buffered until a REST snapshot can anchor the book.
> - Updates already covered by a snapshot are not emitted again.
> - Stale or non-advancing updates are skipped.
> - A broken pu chain or crossed reconstructed book triggers snapshot recovery rather than allowing invalid deltas to continue.
> - An event containing no level changes is represented by a synthetic side="noop" row so that its sequence advance is preserved.
> - Exact rows may be deduplicated when an already processed output is retried.
>
> We therefore cannot describe the object as an unfiltered raw-frame archive or provide an unconditional guarantee that every network frame received from Binance appears in Parquet. The intended guarantee is replay correctness of the accepted snapshot-and-delta sequence.
>
> For the ten files examined, we found no internal pu chain breaks, repeated event batches, or stale or regressing events.
>
> **Q5. What is the snapshot-to-update anchoring rule?**
>
> Yes, snapshot.last_update_id is the snapshot cursor and is intended to anchor subsequent updates.
>
> Binance’s published USD-M Futures procedure documents finding an update whose range bridges the snapshot cursor:
>
> U <= lastUpdateId <= u
>
> The current stream also commonly produces the following valid relationship:
>
> first update pu == snapshot.last_update_id
>
> This can occur even when:
>
> first update U > snapshot.last_update_id
>
> Our collector therefore accepts either pu == snapshot.last_update_id or an event whose U/u range bridges the snapshot cursor. After the first accepted event, normal pu == previous u chaining applies.
>
> The X + 1 range rule should not be imposed on the current Binance Futures feed.
>
> We could not reproduce the reported snapshot mismatch in the downloaded files. The two hour 11 files with leading snapshots had:
>
> AVAXUSDT:
> - Snapshot X: 11412769769975
> - First update U: 11412769774325
> - First update u: 11412769774742
> - First update pu: 11412769769975
>
> NEARUSDT:
> - Snapshot X: 11412769770869
> - First update U: 11412769777543
> - First update u: 11412769777624
> - First update pu: 11412769770869
>
> In both cases, the first update is anchored by pu == X. It is expected that neither event satisfies an X + 1 range test.
>
> These particular hour-start snapshots are locally generated checkpoints containing the preceding hour’s reconstructed closing book. They can be identified by their hour-boundary timestamps, null transaction time, and the preceding final Binance cursor in last_update_id.
>
> Only AVAXUSDT and NEARUSDT had leading checkpoints in the audited hour 11 files. UNIUSDT, ADAUSDT, and LINKUSDT had continuous update chains but no starting book state in those hourly objects.
>
> **Q6. Is there an official per-symbol/hour completeness mechanism beyond /v1/status and min_objects?**
>
> There is currently no public per-symbol/hour completeness certificate or manifest for order-book objects.
>
> The /v1/status endpoint is an availability signal. It counts objects and compares the count with min_objects. It does not verify:
>
> - per-symbol pu continuity;
> - snapshot presence;
> - replay success;
> - crossed books;
> - row counts; or
> - level completeness.
>
> The strongest public check available in the files is the native Binance sequence chain:
>
> current.prev_final_update_id == previous.final_update_id
>
> This check should include the boundary between adjacent hourly files.
>
> Internally, we also have:
>
> - live pu gap detection;
> - snapshot recovery;
> - crossed-book validation;
> - collector health events;
> - an order-book reconstruction/data-quality audit; and
> - optional validated hourly checkpoints.
>
> However, the detailed quality and reliability reports are not currently exposed as a public per-symbol/hour guarantee, and the quality audit is post-publication rather than a hard publication gate. We therefore cannot claim an official public completeness mechanism beyond inspecting the sequence and snapshot fields in the downloaded objects.
>
> **Q7. Are the update IDs Binance-native or provider-remapped?**
>
> For ordinary update rows, they are Binance-native and copied directly:
>
> - U -> first_update_id
> - u -> final_update_id
> - pu -> prev_final_update_id
>
> There is no provider-generated offset, renumbering, per-hour reset, or per-level ID assignment.
>
> For snapshot rows only, the normalized final_update_id column is populated with the same cursor as last_update_id. That is a schema-normalization alias, not a remapping of update-event IDs.
>
> The exact hour 11 to hour 12 continuation across all five symbols is also consistent with the IDs remaining native and not restarting at file boundaries.
>
> **Q8. Does the dataset include every price-level update or only selected levels?**
>
> For each retained Binance full diff-depth event, every entry in Binance’s b and a arrays is included. We do not filter events to the best bid/ask or to a fixed number of top levels.
>
> The values are absolute quantities:
>
> - A quantity greater than zero sets the level to that quantity.
> - A quantity of zero removes the level.
>
> There are two important limitations:
>
> 1. Binance may consolidate multiple internal changes to the same price before publishing an event. The dataset therefore contains every published diff entry in each retained event, not necessarily every internal matching-engine mutation.
> 2. The initial REST snapshot has a finite depth limit, normally 500 in our collector. A locally generated hourly checkpoint contains every level known to the reconstructed book and can grow beyond that initial limit as later diff events introduce levels. It is therefore the full locally reconstructed book, but not proof that every untouched price level outside the initial REST snapshot was known.
>
> In short, updates are not best-level-only, but neither Binance’s diff stream nor a finite REST anchor can prove a globally exhaustive exchange book at every possible depth.
>
> **Overall conclusion for the reported sample**
>
> For the files we examined:
>
> - U == pu + 1 almost never holds, and that is expected.
> - Every within-file pu-to-previous-u link is valid.
> - Every hour 11 to hour 12 boundary is valid.
> - AVAXUSDT and NEARUSDT have valid starting checkpoints and are independently replayable.
> - UNIUSDT, ADAUSDT, and LINKUSDT have continuous deltas but lack a starting snapshot, so those hourly files alone cannot reconstruct the full book from an empty state.
> - We found no evidence of provider ID remapping, provider event batching, or best-level filtering.
> - We cannot provide an unconditional byte-for-byte raw-stream completeness guarantee or a public per-symbol/hour completeness certificate at this time.
>
> Relevant Binance documentation:
>
> Diff Book Depth Streams:
> https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Diff-Book-Depth-Streams
>
> How to Manage a Local Order Book Correctly:
> https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/How-to-manage-a-local-order-book-correctly
>
> Order Book REST endpoint:
> https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Order-Book
>
> Best regards,
>
> CryptoHFTData Support

---

## Integrity note

* No wording, numbers, or links above were modified.
* The reply explicitly covers all Q1–Q8 of the M2-C submission and the
  decisive questions A–H defined in the M2 review protocol.
