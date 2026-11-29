from django.urls import include, path

from teamscorecard.accounts.views import accept
from teamscorecard.analytics import views as analytics
from teamscorecard.api.router import api
from teamscorecard.assistant.views import assistant
from teamscorecard.career import views as career
from teamscorecard.console import admin_views
from teamscorecard.console import views as console
from teamscorecard.myday import settings_views
from teamscorecard.myday import views as myday
from teamscorecard.setup.views import imports

from .health import health, ready
from .pwa import manifest, offline, service_worker

urlpatterns = [
    path("healthz", health),
    path("readyz", ready),
    path("accounts/invitation/<str:token>", accept, name="accept_invitation"),
    path("accounts/", include("allauth.urls")),
    path("", myday.landing),
    path("my", myday.home),
    path("my/log", myday.log_day),
    path("my/log/preview", myday.day_preview),
    path("my/scorecard", myday.scorecard),
    path("my/leave", myday.leave),
    path("my/leave/preview", myday.leave_preview),
    path("my/leave/<uuid:pk>/cancel", myday.cancel_leave),
    path("my/skills", myday.skills),
    path("my/growth", career.growth),
    path("my/growth/<str:kind>", career.own_record),
    path("my/growth/<str:kind>/<uuid:pk>", career.own_record),
    path("my/settings", settings_views.settings_page),
    path("my/settings/export", settings_views.data_export),
    path("my/settings/push", settings_views.push_subscription),
    path("team/schedule", console.calendar),
    path("directory", console.directory),
    path("skills/matrix", console.matrix),
    path("review", console.review),
    path("notifications", myday.notifications),
    path("console", console.today),
    path("console/logs", console.logs),
    path("console/logs/<uuid:pk>", console.log_record),
    path("console/logs/<uuid:pk>/edit", console.edit_log),
    path("console/leave/<uuid:pk>", console.leave_record),
    path("console/leave", console.leave_list),
    path("console/calendar/cell", console.schedule_cell),
    path("console/calendar", console.calendar),
    path("console/schedule", console.planner),
    path("console/skills", console.matrix),
    path("console/promotion", career.promotion),
    path("console/engineers/<uuid:pk>", console.engineer_detail),
    path("console/config", console.config_index),
    path("console/config/<slug:slug>", console.resource),
    path("console/config/<slug:slug>/<uuid:pk>", console.resource),
    path("console/admin/users", admin_views.users),
    path("console/admin/imports", imports),
    path("console/admin/tokens", admin_views.tokens),
    path("console/admin/readiness", admin_views.readiness),
    path("console/admin/audit", admin_views.audit),
    path("console/admin/channels", admin_views.channels),
    path("console/admin/jobs/runs", admin_views.job_runs),
    path("console/admin/jobs/runs/<uuid:pk>", admin_views.job_run),
    path("console/admin/<slug:slug>", console.resource),
    path("console/admin/<slug:slug>/<uuid:pk>", console.resource),
    path("console/<slug:slug>", console.resource),
    path("console/<slug:slug>/<uuid:pk>", console.resource),
    path("analytics", analytics.page),
    path("analytics/engineer/<uuid:pk>", analytics.engineer),
    path("analytics/<slug:page>", analytics.page),
    path("assistant", assistant),
    path("api/v1/", api.urls),
    path("manifest.webmanifest", manifest),
    path("sw.js", service_worker),
    path("offline", offline),
]

handler400 = "teamscorecard.core.middleware.bad_request"
handler403 = "teamscorecard.core.middleware.forbidden"
handler404 = "teamscorecard.core.middleware.not_found"
handler500 = "teamscorecard.core.middleware.generic_error"
