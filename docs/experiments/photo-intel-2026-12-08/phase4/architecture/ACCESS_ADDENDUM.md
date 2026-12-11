# Additional visitor routes

**PROPOSAL pending owner.** This change applies to six more method and path pairs after the second archive proposal. See the [full ledger](../../../../../tests/acceptance/restored_routes.tsv) for all 27 restored pairs. The other 176 pairs remain unavailable under archive scope.

## Visitor decisions

The two sidebar dismissals require an owned person. Each returns only the dismissal fragment. Discovery supplies decades and gallery links for explicitly public archives. The old onboarding modal no longer calls this endpoint. The offline synthetic default retains its former behavior.

**Family stories need a policy choice.** Previously an incoming comment became public immediately. The existing table has a person key, byline, comment, timestamp and identifier. It cannot tell which archive received a comment about a person shared by two archives. In this proposal visitors submit a story for review. A single insert stores the archive and its slug in the existing annotation document, without updating any profile or sending a notification. Guest stories carry an unverified status. A disconnected preview tells the visitor nothing was saved. Existing public comments have no new ownership evidence and stay out of scoped reads.

This restores the submission endpoint. A scoped story form, moderation surface and publication decision remain open. An acknowledgement requires a verified insert. If the connection fails after the insert, retrying might create a second pending item. The parity check requires a direct comment writer to synchronize, and now checks that pending submissions use the annotation store. The HTTP suite tests persisted content, ownership and visibility independently.

**Notification controls stay hidden** on the scoped page pending review. The restored endpoints accept only the authenticated recipient, with no request operands beyond the notice path. A batch updates selected rows one at a time with predicates for account, unread state, key and nullable ownership fields. The old broad user-wide update is gone. A partially successful batch can be retried. A later notice stays unread. The receipt validates the result before rendering a response.

Current database membership must agree with the request before either kind of write. A local lock guards publication against local invalidation. Cross-process transfers still require transactional protection by the database. All evaluation used synthetic data. No live schema or permissions were tested.
