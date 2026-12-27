from contextlib import closing

import httpx
import pytest

from app.review_fixtures import PASSWORD, Fixture
from verify_accounts import Stop, Verification


@pytest.mark.parametrize("uid,existing", [(3, False), (3, True), (2, False)])
def test_auth_check(tmp_path, uid, existing):
    fixture = Fixture(tmp_path)
    fixture.people[uid]["username"] = "dev"
    fixture.db.execute(
        "INSERT INTO keys(user_id,description,token) VALUES(3,'other','unrelated')"
    )
    if existing:
        fixture.db.execute(
            "INSERT INTO keys(user_id,description,token) VALUES(3,'reader-app','existing')"
        )

    def serve(r):
        if r.url.path == "/v1/version":
            return httpx.Response(200, json={"version": "2.3.5", "commit": "faecfa2f"})
        return fixture.handle(
            httpx.Request(
                r.method,
                r.url.copy_with(host="mock.invalid"),
                headers=r.headers,
                content=r.content,
            )
        )

    with (
        closing(fixture.db),
        closing(Verification(httpx.MockTransport(serve))) as check,
    ):
        if uid != 3:
            with pytest.raises(Stop):
                check.run(PASSWORD)
            assert check.posts == 0 and check.gets == 1
        else:
            check.run(PASSWORD)
            assert check.posts == int(not existing)
