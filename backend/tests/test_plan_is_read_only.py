"""Users can see their plan but not change it: only the project owner does, in Supabase."""

from app.routes import plan_routes


def test_the_plan_can_only_be_read():
    methods = {method for route in plan_routes.router.routes for method in route.methods}
    assert methods == {"GET"}
