from django.urls import path

from lantern.casework import views as casework
from lantern.clients import comparing
from lantern.clients import views as clients
from lantern.migration import views as migration
from lantern.organization import administration, audit, shifts
from lantern.organization import views as organization
from lantern.outreach import field, phones, review, sync
from lantern.outreach import views as outreach
from lantern.reporting import views as reporting

urlpatterns = [
    path("health/", organization.health, name="health"),
    path("sign-in/", organization.sign_in, name="sign-in"),
    path("sign-in/code/", organization.sign_in_code, name="sign-in-code"),
    path("sign-out/", organization.sign_out, name="sign-out"),
    path("change-password/", organization.change_password, name="change-password"),
    path("administration/", administration.administration, name="administration"),
    path("administration/users/", administration.users, name="users"),
    path("administration/users/new/", administration.user_details, name="new-user"),
    path("administration/users/<int:pk>/", administration.user_details, name="user"),
    path(
        "administration/users/<int:pk>/reset-password/",
        administration.reset_password,
        name="reset-password",
    ),
    path(
        "administration/users/<int:pk>/reset-second-factor/",
        administration.reset_second_factor,
        name="reset-second-factor",
    ),
    path("administration/<slug:kind>/", administration.listing, name="listing"),
    path("administration/<slug:kind>/new/", administration.listing_item, name="new-listing-item"),
    path("administration/<slug:kind>/<int:pk>/", administration.listing_item, name="listing-item"),
    path("shifts/", shifts.shifts, name="shifts"),
    path("shifts/<int:pk>/join/", shifts.join_shift, name="join-shift"),
    path("shifts/<int:pk>/end/", shifts.end_shift, name="end-shift"),
    path("access-log/", audit.access_log, name="access-log"),
    path("field/", field.field_app, name="field"),
    path("field/service-worker.js", field.service_worker, name="service-worker"),
    path("api/field", field.field_data, name="field-data"),
    path("api/sync", sync.sync, name="sync"),
    path("shifts/<int:pk>/", outreach.shift_details, name="shift"),
    path("clients/", clients.clients, name="clients"),
    path("clients/<int:pk>/", clients.client_details, name="client"),
    path("clients/<int:pk>/change/", clients.change_client, name="change-client"),
    path("clients/<int:pk>/share/", clients.share_client, name="share-client"),
    path("clients/<int:pk>/encounters/", clients.find_encounters, name="find-encounters"),
    path(
        "clients/<int:pk>/encounters/<uuid:encounter>/",
        clients.link_encounter,
        name="link-encounter",
    ),
    path(
        "clients/<int:pk>/links/<int:link_pk>/undo/", clients.undo_encounter_link, name="undo-link"
    ),
    path("clients/named/", clients.named_encounters, name="named-encounters"),
    path("clients/<int:pk>/withdraw/", clients.withdraw_consent, name="withdraw-consent"),
    path(
        "clients/without-consent/", clients.clients_without_consent, name="clients-without-consent"
    ),
    path(
        "clients/without-consent/<int:pk>/",
        clients.client_without_consent,
        name="client-without-consent",
    ),
    path("clients/duplicates/", comparing.duplicates, name="duplicates"),
    path("clients/duplicates/look/", comparing.look_for_duplicates, name="look-for-duplicates"),
    path("clients/duplicates/<int:pk>/", comparing.compare, name="compare"),
    path("clients/<int:pk>/merges/<int:merge_pk>/undo/", comparing.separate, name="undo-merge"),
    path("clients/new/", clients.new_client, name="new-client"),
    path("clients/<int:pk>/cases/", casework.cases_of_client, name="client-cases"),
    path("my-day/", casework.my_day, name="my-day"),
    path("cases/", casework.cases, name="cases"),
    path("cases/<int:pk>/", casework.case_details, name="case"),
    path("cases/<int:pk>/assign/", casework.assign_case, name="assign-case"),
    path("cases/<int:pk>/notes/", casework.write_note, name="write-note"),
    path("notes/<int:pk>/", casework.restricted_note, name="restricted-note"),
    path("cases/<int:pk>/plan/", casework.plan, name="plan"),
    path("tasks/<int:pk>/finish/", casework.finish_task, name="finish-task"),
    path("goals/<int:pk>/reach/", casework.reach_goal, name="reach-goal"),
    path("cases/<int:pk>/refer/", casework.refer, name="refer"),
    path("referrals/<int:pk>/", casework.update_referral, name="update-referral"),
    path("cases/<int:pk>/state/", casework.change_state, name="change-state"),
    path("dashboard/", reporting.dashboard, name="dashboard"),
    path("reports/", reporting.reports, name="reports"),
    path("reports/export/", reporting.export_report, name="export-report"),
    path("reports/freeze/", reporting.freeze_report, name="freeze-report"),
    path("reports/frozen/", reporting.frozen_reports, name="frozen-reports"),
    path("reports/frozen/<int:pk>/", reporting.frozen_report, name="frozen-report"),
    path("reports/save/", reporting.save_report, name="save-report"),
    path("reports/saved/<int:pk>/", reporting.saved_report, name="saved-report"),
    path("targets/", reporting.targets, name="targets"),
    path("targets/new/", reporting.target_details, name="new-target"),
    path("targets/<int:pk>/", reporting.target_details, name="target"),
    path("measures/new/", reporting.new_measure, name="new-measure"),
    path("imports/", migration.imports, name="imports"),
    path("imports/<int:pk>/", migration.import_details, name="import"),
    path("imports/<int:pk>/map/", migration.map_import, name="map-import"),
    path("imports/<int:pk>/approve/", migration.approve_import, name="approve-import"),
    path("imports/<int:pk>/sign/", migration.sign_import, name="sign-import"),
    path("imports/<int:pk>/undo/", migration.undo_import, name="undo-import"),
    path("phones/", phones.phones, name="phones"),
    path("phones/<uuid:pk>/", phones.block_phone, name="block-phone"),
    path("records-to-review/", review.rejected_records, name="rejected-records"),
    path("records-to-review/<int:pk>/", review.rejected_record, name="rejected-record"),
    path("encounters/<uuid:pk>/", outreach.encounter_details, name="encounter"),
    path("encounters/<uuid:pk>/correct/", outreach.correct_encounter, name="correct-encounter"),
    path("", organization.home, name="home"),
]
