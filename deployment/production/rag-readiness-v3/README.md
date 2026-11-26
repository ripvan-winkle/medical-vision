# Vision v0.54 readiness-v3

This overlay applies a two-second InnoDB row-lock budget to each new connection
from the dedicated readiness-v3 engine. It leaves the server-wide default and
the 10-second application acceptance deadline in place. The patch refuses any
unexpected readiness module.

Use the reviewed linux/amd64 base tagged `vision-v054-readiness-v3:isolated`.
Its local Docker image ID must be
`sha256:94269c0d1539d9712ff71c7e7d9cdc46ee272ef69e32f52df0d9aa5ab893996f`.

```sh
test "$(docker image inspect --format '{{.Id}}' vision-v054-readiness-v3:isolated)" = \
  sha256:94269c0d1539d9712ff71c7e7d9cdc46ee272ef69e32f52df0d9aa5ab893996f
docker build --network none --pull=false -t vision-v054-readiness-v3:session-bound .
```

The writer needs `UPDATE (native_operation_id)` on
`medical_ai.vision_knowledge_turns` in addition to its existing column grants.
Use the dedicated writer and its existing network-bound account. Apply and
verify the narrow change on the isolated replica before approving the identical
production grant.

Run `verify_fixture.py` inside the candidate with the isolated MySQL, Milvus
and loopback provider fixture. Prepare a fresh invitation epoch and dedicated
fixture volume. The verifier checks the fixture server UUID and provider before
sending requests. It holds the authorization row lock beyond ten seconds,
checks for a bounded nonacceptance response and absence of a late receipt,
then verifies two durable turns, their citations, and the exact provider count.
It removes its fixture generation permit when it exits.
