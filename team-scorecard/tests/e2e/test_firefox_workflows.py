import ipaddress
import os
import re
import socket
import ssl
import threading
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

import pytest
import uvicorn
from allauth.mfa.models import Authenticator
from allauth.mfa.totp.internal.auth import format_hotp_value, generate_totp_secret, hotp_value
from allauth.mfa.utils import encrypt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from selenium import webdriver
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from teamscorecard.daylog.models import DailyLog
from teamscorecard.myday.views import engineer_today
from teamscorecard.rules.calendar import is_team_working_day
from teamscorecard.rules.repository import Repository

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def https_server(tmp_path, collected_static):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = tmp_path / "test-cert.pem", tmp_path / "test-key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    from teamscorecard.core.asgi import application

    server = uvicorn.Server(
        uvicorn.Config(
            application,
            host="127.0.0.1",
            port=port,
            ssl_certfile=str(cert_path),
            ssl_keyfile=str(key_path),
            log_level="warning",
            access_log=False,
            timeout_keep_alive=2,
            timeout_graceful_shutdown=5,
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"https://127.0.0.1:{port}"
    context = ssl.create_default_context(cafile=str(cert_path))
    for _ in range(100):
        try:
            with urllib.request.urlopen(base + "/healthz", context=context, timeout=1) as response:
                assert response.status == 204
            break
        except OSError:
            time.sleep(0.1)
    else:
        server.should_exit = True
        thread.join(timeout=10)
        pytest.fail("The isolated HTTPS application server did not start.")
    yield base
    server.should_exit = True
    thread.join(timeout=15)
    assert not thread.is_alive()


@pytest.fixture(scope="session")
def collected_static():
    from django.core.management import call_command

    call_command("collectstatic", interactive=False, verbosity=0)


@pytest.fixture
def browser(tmp_path, request):
    binary = os.environ.get("FIREFOX_BINARY")
    driver = os.environ.get("GECKODRIVER_BINARY")
    if not binary or not driver:
        pytest.fail("Required real Firefox tooling is missing: set FIREFOX_BINARY and GECKODRIVER_BINARY.")
    options = Options()
    options.binary_location = binary
    options.add_argument("-headless")
    profile = tmp_path / "firefox-profile"
    chrome = profile / "chrome"
    chrome.mkdir(parents=True)
    (chrome / "userChrome.css").write_text(
        ":root, #navigator-toolbox { min-width: 0 !important; }", encoding="utf-8"
    )
    options.profile = str(profile)
    options.set_preference("toolkit.legacyUserProfileCustomizations.stylesheets", True)
    options.accept_insecure_certs = True  # Trust only the isolated test server's ephemeral certificate.
    options.set_preference("datareporting.healthreport.uploadEnabled", False)
    options.set_preference("toolkit.telemetry.enabled", False)
    if getattr(request, "param", None) in {"light", "dark"}:
        options.set_preference(
            "layout.css.prefers-color-scheme.content-override", 0 if request.param == "dark" else 1
        )
    instance = webdriver.Firefox(
        options=options, service=Service(executable_path=driver, log_output=str(tmp_path / "geckodriver.log"))
    )
    resize_viewport(instance, 1366, 900)
    yield instance
    instance.quit()


def resize_viewport(browser, width, height):
    browser.set_window_size(width, height)
    WebDriverWait(browser, 10).until(lambda b: b.execute_script("return window.innerWidth") == width)
    browser.execute_async_script(
        "const done=arguments[arguments.length-1];"
        "document.fonts.ready.then(()=>requestAnimationFrame(()=>requestAnimationFrame(done)));"
    )


def assert_no_horizontal_overflow(browser):
    assert browser.execute_script(
        """
        const shell = document.querySelector('.shell');
        return document.documentElement.scrollWidth <= innerWidth && (!shell || shell.scrollWidth <= shell.clientWidth);
        """
    ), (
        browser.current_url,
        browser.execute_script(
            "return [...document.querySelectorAll('body *')].map(e=>({tag:e.tagName,id:e.id,classes:e.className,"
            "right:e.getBoundingClientRect().right,width:e.getBoundingClientRect().width}))"
            ".filter(e=>e.right>innerWidth+0.5).sort((a,b)=>b.right-a.right).slice(0,20)"
        ),
    )


def contrast_ratio(first, second):
    def luminance(colour):
        channels = [int(value) / 255 for value in re.findall(r"\d+", colour)[:3]]
        assert len(channels) == 3, colour
        linear = [
            value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels
        ]
        return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))

    values = sorted((luminance(first), luminance(second)))
    return (values[1] + 0.05) / (values[0] + 0.05)


def assert_rendered_text_contrast(browser):
    samples = browser.execute_script(
        """
        return [...document.querySelectorAll('body *')].filter(e =>
          e.getClientRects().length && !e.closest('svg, :disabled') &&
          [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())
        ).map(e => {
          let parent = e, background = 'rgba(0, 0, 0, 0)';
          while (parent && background === 'rgba(0, 0, 0, 0)') {
            background = getComputedStyle(parent).backgroundColor;
            parent = parent.parentElement;
          }
          return {text:e.textContent.trim().slice(0,80), colour:getComputedStyle(e).color, background};
        });
        """
    )
    assert samples
    failures = [
        {**sample, "ratio": contrast_ratio(sample["colour"], sample["background"])}
        for sample in samples
        if contrast_ratio(sample["colour"], sample["background"]) < 4.5
    ]
    assert not failures, (browser.current_url, failures)
    controls = browser.execute_script(
        """
        return [...document.querySelectorAll('input:not([type=hidden]):not([type=radio]):not([type=checkbox]), select, textarea')]
          .filter(e => e.getClientRects().length && !e.disabled).map(e => {
            const style = getComputedStyle(e);
            return {name:e.name, border:style.borderTopColor, background:style.backgroundColor};
          });
        """
    )
    assert all(contrast_ratio(control["border"], control["background"]) >= 3 for control in controls), (
        browser.current_url,
        controls,
    )


def tab_to(browser, target, limit=150):
    for _ in range(limit):
        active = browser.switch_to.active_element
        if active == target:
            return active
        ActionChains(browser).send_keys(Keys.TAB).perform()
    pytest.fail(f"Keyboard focus did not reach {target.get_attribute('outerHTML')}.")


@pytest.mark.parametrize("browser", ["light", "dark"], indirect=True)
def test_keyboard_skip_navigation_forms_and_rendered_theme_contrast(
    browser, https_server, actors, settings, request
):
    from teamscorecard.org.models import Skill, SkillArea
    from teamscorecard.skills.models import SkillRating

    settings.CSRF_TRUSTED_ORIGINS = [https_server]
    employee = actors["employee"]
    skill = Skill.objects.create(name="Keyboard skill", area=SkillArea.objects.create(name="Keyboard area"))
    SkillRating.objects.create(
        engineer=employee,
        skill=skill,
        self_level=2,
        assessed_on=engineer_today(employee),
        validated_level=3,
        target_level=3,
        validated_by=actors["manager"],
        validated_on=engineer_today(employee),
    )
    sign_in(browser, https_server, employee.user, enroll(employee.user))
    assert browser.execute_script("return matchMedia('(prefers-color-scheme:dark)').matches") == (
        request.node.callspec.params["browser"] == "dark"
    )
    for width in (1366, 360):
        resize_viewport(browser, width, 900)
        for path in ("/my", "/my/log", "/my/scorecard", "/my/leave", "/my/skills", "/my/settings"):
            browser.get(https_server + path)
            assert_no_horizontal_overflow(browser)
            assert_rendered_text_contrast(browser)
            browser.find_element(By.TAG_NAME, "body").send_keys(Keys.TAB)
            skip = browser.switch_to.active_element
            assert skip.get_attribute("class") == "skip"
            assert skip.rect["y"] >= 0
            skip.send_keys(Keys.ENTER)
            assert browser.switch_to.active_element.get_attribute("id") == "main"
        browser.get(https_server + "/my/skills")
        radio = browser.find_element(By.CSS_SELECTOR, 'input[name=self_level][value="2"]')
        tab_to(browser, radio)
        radio.send_keys(Keys.ARROW_RIGHT)
        chosen = browser.find_element(By.CSS_SELECTOR, 'input[name=self_level][value="3"]')
        assert chosen.is_selected()
        undo = browser.find_element(By.CSS_SELECTOR, "button[type=reset]")
        tab_to(browser, undo)
        undo.send_keys(Keys.ENTER)
        assert radio.is_selected() and not chosen.is_selected()
        assert SkillRating.objects.get(engineer=employee, skill=skill).self_level == 2
    sign_out(browser, https_server)
    sign_in(browser, https_server, actors["manager"], enroll(actors["manager"]))
    resize_viewport(browser, 1366, 900)
    browser.get(https_server + "/console")
    rail = browser.find_element(By.CSS_SELECTOR, ".sidebar")
    toggle = browser.find_element(By.ID, "rail-toggle")
    full_width = rail.rect["width"]
    toggle.send_keys(Keys.ENTER)
    assert toggle.get_attribute("aria-pressed") == "true"
    assert rail.rect["width"] < full_width / 2
    assert rail.find_element(By.CSS_SELECTOR, 'a[href="/console"]').get_attribute("aria-current") == "page"
    browser.refresh()
    toggle = browser.find_element(By.ID, "rail-toggle")
    assert toggle.get_attribute("aria-pressed") == "true"
    toggle.send_keys(Keys.ENTER)
    assert toggle.get_attribute("aria-pressed") == "false"
    resize_viewport(browser, 360, 900)
    for path in ("/console", "/skills/matrix", "/console/calendar", "/console/schedule"):
        browser.get(https_server + path)
        assert_no_horizontal_overflow(browser)
        assert_rendered_text_contrast(browser)
    cell = browser.find_element(By.CSS_SELECTOR, "a.cell")
    tab_to(browser, cell)
    cell.send_keys(Keys.ENTER)
    WebDriverWait(browser, 15).until(
        lambda b: b.switch_to.active_element.get_attribute("id") == "schedule-cell-title"
    )
    editor = browser.find_element(By.ID, "schedule-cell-form")
    tab_to(browser, editor.find_element(By.NAME, "planned_hours"))
    focused = browser.switch_to.active_element
    assert focused.is_displayed()
    rectangle = focused.rect
    assert browser.execute_script(
        "const r=arguments[0].getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight - 70;",
        focused,
    ), rectangle


def enroll(user):
    user.set_password("Fictional-test-only-9!cX")
    user.save()
    secret = generate_totp_secret()
    Authenticator.objects.filter(user=user).delete()
    Authenticator.objects.create(user=user, type="totp", data={"secret": encrypt(secret)})
    return secret


def sign_in(browser, base, user, secret):
    browser.get(base + "/accounts/login/")
    browser.find_element(By.NAME, "login").send_keys(user.email)
    browser.find_element(By.NAME, "password").send_keys("Fictional-test-only-9!cX")
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    code = WebDriverWait(browser, 15).until(EC.presence_of_element_located((By.NAME, "code")))
    code.send_keys(unused_totp(browser, secret))
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    WebDriverWait(browser, 15).until(lambda b: "/accounts/" not in b.current_url)


def unused_totp(browser, secret):
    used = getattr(browser, "_used_totp_counters", {})
    remaining = 30 - time.time() % 30
    if remaining < 5 or used.get(secret) == int(time.time()) // 30:
        time.sleep(remaining + 0.2)
    counter = int(time.time()) // 30
    used[secret] = counter
    browser._used_totp_counters = used
    return format_hotp_value(hotp_value(secret, counter))


def sign_out(browser, base):
    browser.get(base + "/accounts/logout/")
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()


def fill(browser, name, value):
    field = browser.find_element(By.NAME, name)
    field.clear()
    field.send_keys(str(value))
    return field


def set_date(browser, name, day, root=None):
    browser.execute_script(
        "arguments[0].value = arguments[1];"
        "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));"
        "arguments[0].dispatchEvent(new Event('change', {bubbles:true}));",
        (root or browser).find_element(By.NAME, name),
        day.isoformat(),
    )


def assert_denied(browser, url, status):
    browser.get(url)
    assert "Unable to complete this request." in browser.find_element(By.TAG_NAME, "body").text
    actual = browser.execute_async_script(
        "const done = arguments[arguments.length - 1];"
        "fetch(location.href, {credentials: 'same-origin'}).then(r => done(r.status));"
    )
    assert actual == status


def drain_jobs():
    import asyncio

    from procrastinate.contrib.django import app

    async def work():
        async with app.open_async():
            await app.run_worker_async(wait=False, install_signal_handlers=False)

    with app.replace_connector(app.connector.get_worker_connector()):
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(work())


def test_invitation_real_totp_enrollment_and_assistant(browser, https_server, actors, settings):
    from teamscorecard.accounts.models import User
    from teamscorecard.accounts.services import issue_invitation

    settings.CSRF_TRUSTED_ORIGINS = [https_server]
    settings.APP_BASE_URL = https_server
    employee = actors["employee"]
    employee.user = None
    employee.email = "fictional-browser-invitation@example.com"
    employee.save()
    _, token = issue_invitation(employee.email, ["engineer"], actors["ops"])
    browser.get(https_server + "/accounts/invitation/" + token)
    fill(browser, "display_name", employee.full_name)
    fill(browser, "password", "Fictional-test-only-9!cX")
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    WebDriverWait(browser, 15).until(EC.url_contains("/accounts/login/"))
    fill(browser, "login", employee.email)
    fill(browser, "password", "Fictional-test-only-9!cX")
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    WebDriverWait(browser, 15).until(EC.url_contains("/accounts/2fa/"))
    browser.get(https_server + "/my")
    assert "/accounts/2fa/" in browser.current_url
    browser.get(https_server + "/accounts/2fa/totp/activate/")
    if "/accounts/reauthenticate/" in browser.current_url:
        fill(browser, "password", "Fictional-test-only-9!cX")
        browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
        WebDriverWait(browser, 15).until(EC.url_contains("/accounts/2fa/totp/activate/"))
    secret = browser.find_element(By.ID, "authenticator_secret").get_attribute("value")
    assert secret
    fill(browser, "code", unused_totp(browser, secret))
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    WebDriverWait(browser, 15).until(lambda b: not b.current_url.endswith("/accounts/2fa/totp/activate/"))
    user = User.objects.get(email=employee.email)
    assert Authenticator.objects.get(user=user, type="totp").data["secret"] != secret
    employee.refresh_from_db()
    assert employee.user_id == user.pk
    sign_out(browser, https_server)
    sign_in(browser, https_server, user, secret)
    assert browser.current_url == https_server + "/my"
    browser.get(https_server + "/assistant")
    fill(browser, "message", "Log 5.125 h Case work on 2610290040005678")
    browser.find_element(By.CSS_SELECTOR, "form button").click()
    assert "5.25 h" in browser.find_element(By.TAG_NAME, "main").text
    assert not DailyLog.objects.filter(engineer=employee).exists()
    browser.find_element(By.CSS_SELECTOR, "form input[name=confirm] + button").click()
    WebDriverWait(browser, 15).until(EC.url_contains("/my/log?date="))
    log = DailyLog.objects.get(engineer=employee)
    assert log.status == "draft" and log.total_hours == 5.25
    browser.find_element(By.CSS_SELECTOR, "button[value=submit]").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/my"))
    browser.get(https_server + "/assistant")
    fill(browser, "message", "Log 2 h Case work on 2610290040005678")
    browser.find_element(By.CSS_SELECTOR, "form button").click()
    browser.find_element(By.CSS_SELECTOR, "form input[name=confirm] + button").click()
    assert "already submitted" in browser.find_element(By.TAG_NAME, "main").text
    log.refresh_from_db()
    assert log.status == "submitted" and log.total_hours == 5.25


def test_real_mfa_dynamic_split_review_and_mobile(browser, https_server, actors, settings):
    from teamscorecard.jobs.models import JobRun
    from teamscorecard.jobs.tasks import run_job

    settings.CSRF_TRUSTED_ORIGINS = [https_server]
    settings.APP_BASE_URL = https_server
    employee, manager = actors["employee"], actors["manager"]
    employee_secret, manager_secret = enroll(employee.user), enroll(manager)
    sign_in(browser, https_server, employee.user, employee_secret)
    today = engineer_today(employee)
    day = today
    while not is_team_working_day(Repository.team_fact(employee.team), day):
        day -= timedelta(days=1)
    run_job(JobRun.objects.create(job_code="F1", team=employee.team, run_date=day, slot="browser").pk)
    assert DailyLog.objects.get(engineer=employee, log_date=day).status == "draft"
    browser.get(https_server + f"/my/log?date={day}")
    fill(browser, "new_cases", 3)
    stepper = browser.find_element(By.ID, "id_new_cases").find_element(By.XPATH, "..")
    stepper.find_element(By.CSS_SELECTOR, "button[aria-label^=Increase]").click()
    assert browser.find_element(By.ID, "id_new_cases").get_attribute("value") == "4"
    stepper.find_element(By.CSS_SELECTOR, "button[aria-label^=Decrease]").click()
    assert browser.find_element(By.ID, "id_new_cases").get_attribute("value") == "3"
    fill(browser, "cases_resolved", 2)
    hours = browser.find_element(By.ID, "id_entries-0-hours")
    hours.clear()
    hours.send_keys("5.125")
    hours.send_keys(Keys.TAB)
    assert hours.get_attribute("value") == "5.25"
    WebDriverWait(browser, 15).until(
        lambda driver: "case number" in driver.find_element(By.ID, "hours-warning").text.lower()
    )
    assert (
        browser.execute_script("return getComputedStyle(document.querySelector('.totals')).position")
        == "static"
    )
    browser.find_element(By.ID, "add-entry").click()
    Select(browser.find_element(By.ID, "id_entries-1-category")).select_by_value(str(actors["category"].pk))
    browser.find_element(By.ID, "id_entries-1-hours").clear()
    browser.find_element(By.ID, "id_entries-1-hours").send_keys("2.75")
    browser.find_element(By.ID, "id_entries-1-hours").send_keys(Keys.TAB)
    WebDriverWait(browser, 15).until(lambda driver: driver.find_element(By.ID, "total-hours").text == "8.00")
    fill(browser, "entries-1-hours", "12")
    browser.find_element(By.CSS_SELECTOR, "button[value=draft]").click()
    assert "16" in browser.find_element(By.CLASS_NAME, "errorlist").text
    assert DailyLog.objects.get(engineer=employee, log_date=day).total_hours == 0
    fill(browser, "entries-1-hours", "2.75")
    browser.find_element(By.CSS_SELECTOR, "button[value=draft]").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/my"))
    assert DailyLog.objects.get(engineer=employee, log_date=day).status == "draft"
    browser.get(https_server + f"/my/log?date={day}")
    for index in range(2):
        browser.find_element(By.ID, f"id_entries-{index}-case_number").send_keys("2610290040005678")
    browser.find_element(By.CSS_SELECTOR, "button[value=submit]").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/my"))
    log = DailyLog.objects.get(engineer=employee, log_date=day)
    assert log.status == "submitted" and log.total_hours == 8 and log.cases_resolved == 2
    browser.get(https_server + "/my/scorecard")
    chart = browser.find_element(By.CSS_SELECTOR, "[data-chart=utilization] svg")
    assert chart.rect["width"] > 100 and chart.rect["height"] > 100
    tiles = {
        tile.find_element(By.TAG_NAME, "h2").text: tile.find_element(By.CLASS_NAME, "value").text
        for tile in browser.find_elements(By.CSS_SELECTOR, ".metrics .metric")
    }
    assert "Cases resolved" in tiles and "Open backlog" in tiles
    assert tiles["Utilization"].endswith("%") and tiles["Compliance"].endswith("%")
    browser.find_element(By.ID, "scorecard-previous").click()
    browser.find_element(By.ID, "scorecard-latest").click()
    browser.find_element(By.ID, "scorecard-month").click()
    assert browser.find_element(By.ID, "scorecard-month").get_attribute("aria-current") == "page"
    browser.get(https_server + f"/analytics/engineer/{employee.pk}")
    WebDriverWait(browser, 15).until(
        lambda b: all(
            b.find_elements(By.CSS_SELECTOR, f"[data-chart={kind}] svg")
            for kind in ("utilization", "cases", "category-hours")
        )
    )
    assert len(browser.find_elements(By.CSS_SELECTOR, ".metrics .metric")) == 6
    assert "Next 14 days" in browser.find_element(By.TAG_NAME, "main").text
    browser.get(https_server + "/my/scorecard")
    resize_viewport(browser, 390, 844)
    artifacts = Path("artifacts")
    artifacts.mkdir(exist_ok=True)
    if not browser.execute_script("return document.documentElement.scrollWidth <= window.innerWidth"):
        browser.save_screenshot(str(artifacts / "engineer-mobile-overflow.png"))
    assert_no_horizontal_overflow(browser)
    browser.save_screenshot(str(artifacts / "engineer-mobile.png"))
    browser.get(https_server + "/accounts/logout/")
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    sign_in(browser, https_server, manager, manager_secret)
    browser.get(https_server + f"/console/logs/{log.pk}")
    Select(browser.find_element(By.NAME, "action")).select_by_value("return")
    browser.find_element(By.NAME, "comment").send_keys("Check the category split.")
    browser.find_element(By.CSS_SELECTOR, "form button").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/review"))
    log.refresh_from_db()
    assert log.status == "returned"
    resize_viewport(browser, 1366, 900)
    browser.get(https_server + "/console")
    WebDriverWait(browser, 15).until(
        lambda b: all(
            b.find_elements(By.CSS_SELECTOR, f"[data-chart={kind}] svg")
            for kind in ("team-hours", "availability")
        )
    )
    browser.save_screenshot(str(artifacts / "manager-console.png"))
    from teamscorecard.daylog.services import save_day

    peer_logs = []
    for selected_day, blockers in ((day, ""), (day - timedelta(days=1), "Would like a second look.")):
        existing = DailyLog.objects.filter(engineer=actors["peer_profile"], log_date=selected_day).first()
        peer_logs.append(
            save_day(
                actors["peer"],
                actors["peer_profile"],
                selected_day,
                existing.version if existing else 0,
                {"cases_resolved": 1},
                [
                    {
                        "category_id": str(actors["category"].pk),
                        "hours": "8",
                        "case_number": "2610290040005678",
                    }
                ],
                blockers=blockers,
                submit=True,
            )[0]
        )
    browser.get(https_server + "/review")
    browser.find_element(By.ID, "approve-all-clean").click()
    WebDriverWait(browser, 10).until(EC.alert_is_present()).accept()
    WebDriverWait(browser, 15).until(
        EC.text_to_be_present_in_element((By.TAG_NAME, "main"), "Reviewed 1 logs")
    )
    for row in peer_logs:
        row.refresh_from_db()
    assert [row.status for row in peer_logs] == ["approved", "submitted"]
    sign_out(browser, https_server)
    sign_in(browser, https_server, employee.user, employee_secret)
    browser.get(https_server + f"/my/log?date={day}")
    assert "Check the category split." in browser.find_element(By.TAG_NAME, "main").text
    fill(browser, "highlights", "Checked both case lines.")
    browser.find_element(By.CSS_SELECTOR, "button[value=submit]").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/my"))
    sign_out(browser, https_server)
    sign_in(browser, https_server, manager, manager_secret)
    browser.get(https_server + f"/console/logs/{log.pk}")
    Select(browser.find_element(By.NAME, "action")).select_by_value("approve")
    browser.find_element(By.CSS_SELECTOR, "form button").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/review"))
    log.refresh_from_db()
    assert log.status == "approved"
    sign_out(browser, https_server)
    sign_in(browser, https_server, employee.user, employee_secret)
    browser.get(https_server + f"/my/log?date={day}")
    assert not browser.find_element(By.NAME, "highlights").is_enabled()
    assert "This day is read-only" in browser.find_element(By.TAG_NAME, "main").text


def test_leave_publish_quality_skills_career_and_scoping(browser, https_server, actors, settings):
    from django.utils import timezone

    from teamscorecard.career.models import Certification, PromotionEvidence
    from teamscorecard.jobs.models import JobRun, JobSetting
    from teamscorecard.notify.models import Notification
    from teamscorecard.org.models import CertTrack, KpiTarget, LadderRequirement, Skill, SkillArea
    from teamscorecard.rules.workforce import current_cycle
    from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
    from teamscorecard.scorecards.models import CoachingNote, QualityScore
    from teamscorecard.skills.models import SkillRating

    settings.CSRF_TRUSTED_ORIGINS = [https_server]
    settings.APP_BASE_URL = https_server
    employee, peer, manager = actors["employee"], actors["peer"], actors["manager"]
    employee_secret, peer_secret, manager_secret = (
        enroll(employee.user),
        enroll(peer),
        enroll(manager),
    )
    area = SkillArea.objects.create(name="Fictional browser validation")
    skill = Skill.objects.create(
        name="Fictional troubleshooting", area=area, is_critical=True, min_coverage=2
    )
    SkillRating.objects.create(
        engineer=actors["peer_profile"], skill=skill, validated_level=3, target_level=3
    )
    requirement = LadderRequirement.objects.create(
        name="Fictional mentoring evidence", level="l2", evidence_type="mentoring"
    )
    KpiTarget.objects.create(
        name="Fictional CSAT",
        kpi="csat",
        scope="engineer",
        engineer=employee,
        target=90,
        amber=85,
        red=80,
        direction="higher_is_better",
    )
    JobSetting.objects.create(job_code="F7", enabled=True)
    today = engineer_today(employee)
    Certification.objects.create(
        engineer=employee,
        exam_code="BROWSER-1",
        title="Fictional browser certification",
        tier="associate",
        track=CertTrack.objects.create(name="Browser certification track"),
        status="earned",
        renewal_due=today + timedelta(days=30),
        partner_skilling=True,
        exam_retiring=True,
    )
    leave_day = today + timedelta(days=1)
    while not is_team_working_day(Repository.team_fact(employee.team), leave_day):
        leave_day += timedelta(days=1)
    sign_in(browser, https_server, employee.user, employee_secret)
    assert_denied(browser, https_server + "/analytics/overview", 403)
    assert_denied(browser, https_server + f"/analytics/engineer/{actors['peer_profile'].pk}", 404)
    browser.get(https_server + "/my/scorecard")
    assert "95.0%" not in browser.find_element(By.TAG_NAME, "main").text
    browser.get(https_server + "/my/leave")
    if leave_day.replace(day=1) != today.replace(day=1):
        browser.find_element(By.ID, "leave-calendar-next").click()
    date_selector = f'[data-leave-date="{leave_day}"]'
    WebDriverWait(browser, 15).until(EC.element_to_be_clickable((By.CSS_SELECTOR, date_selector)))
    browser.find_element(By.CSS_SELECTOR, "input[name=leave_type][value=annual]").click()
    browser.find_element(By.CSS_SELECTOR, date_selector).click()
    following = leave_day + timedelta(days=1)
    while not is_team_working_day(Repository.team_fact(employee.team), following):
        following += timedelta(days=1)
    browser.find_element(By.CSS_SELECTOR, f'[data-leave-date="{following}"]').click()
    assert browser.find_element(By.NAME, "start_date").get_attribute("value") == leave_day.isoformat()
    assert browser.find_element(By.NAME, "end_date").get_attribute("value") == following.isoformat()
    browser.find_element(By.CSS_SELECTOR, date_selector).click()
    assert browser.find_element(By.NAME, "end_date").get_attribute("value") == leave_day.isoformat()
    WebDriverWait(browser, 15).until(
        lambda driver: "1 working day" in driver.find_element(By.ID, "leave-working-days").text
    )
    resize_viewport(browser, 360, 800)
    assert_no_horizontal_overflow(browser)
    Path("artifacts").mkdir(exist_ok=True)
    browser.save_screenshot(str(Path("artifacts") / "leave-calendar-mobile.png"))
    resize_viewport(browser, 1366, 900)
    browser.find_element(By.ID, "leave-send").click()
    WebDriverWait(browser, 15).until(
        EC.text_to_be_present_in_element((By.TAG_NAME, "main"), "1 working days")
    )
    leave = LeaveRequest.objects.get(engineer=employee)
    drain_jobs()
    assert Notification.objects.filter(user=manager, kind="N5").exists()
    assert JobRun.objects.get(job_code="F7", slot=str(leave.pk)).status == "succeeded"
    resize_viewport(browser, 360, 800)
    browser.find_element(By.CSS_SELECTOR, '.bottom-nav a[href="/my/settings"]').click()
    more = browser.find_element(By.CSS_SELECTOR, 'nav[aria-label="More navigation"]')
    more.find_element(By.CSS_SELECTOR, 'a[href="/my/skills"]').click()
    browser.find_element(By.CSS_SELECTOR, 'input[name=self_level][value="3"]').click()
    browser.find_element(By.CSS_SELECTOR, "button[type=reset]").click()
    assert not browser.find_element(By.CSS_SELECTOR, 'input[name=self_level][value="3"]').is_selected()
    browser.find_element(By.CSS_SELECTOR, 'input[name=self_level][value="3"]').click()
    assert_no_horizontal_overflow(browser)
    resize_viewport(browser, 1366, 900)
    browser.find_element(By.NAME, "wants_to_grow").click()
    browser.find_element(By.CSS_SELECTOR, "form button").click()
    rating = SkillRating.objects.get(engineer=employee, skill=skill)
    assert rating.self_level == 3 and rating.validated_level is None
    before = Repository.readiness(employee, today)["percent"]
    browser.get(https_server + "/my/growth/evidence")
    Select(browser.find_element(By.NAME, "requirement")).select_by_value(str(requirement.pk))
    Select(browser.find_element(By.NAME, "target_level")).select_by_value("l2")
    Select(browser.find_element(By.NAME, "evidence_type")).select_by_value("mentoring")
    fill(browser, "cycle", current_cycle(today))
    fill(browser, "description", "Shared a fictional troubleshooting walkthrough.")
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/my/growth"))
    evidence = PromotionEvidence.objects.get(engineer=employee)
    assert evidence.status == "submitted"
    sign_out(browser, https_server)
    sign_in(browser, https_server, manager, manager_secret)
    browser.get(https_server + "/analytics/overview")
    WebDriverWait(browser, 15).until(
        lambda b: all(
            b.find_elements(By.CSS_SELECTOR, f'[data-chart="{chart}"] svg')
            for chart in ("engineer-utilization", "category-weeks", "backlog")
        )
    )
    choices = Select(browser.find_element(By.NAME, "team"))
    assert str(actors["team"].pk) in [option.get_attribute("value") for option in choices.options]
    assert str(actors["other_team"].pk) not in [option.get_attribute("value") for option in choices.options]
    browser.get(https_server + "/analytics/time?weeks=1")
    WebDriverWait(browser, 15).until(
        lambda b: all(
            b.find_elements(By.CSS_SELECTOR, f'[data-chart="{chart}"] svg')
            for chart in ("pareto", "nonproductive")
        )
    )
    browser.get(https_server + "/analytics/cases?weeks=1")
    WebDriverWait(browser, 15).until(
        lambda b: all(
            b.find_elements(By.CSS_SELECTOR, f'[data-chart="{chart}"] svg')
            for chart in (
                "cases",
                "net-flow",
                "fcr-weeks",
                "aht-weeks",
                "engineer-backlog",
                "escalation-workloads",
            )
        )
    )
    assert len(browser.find_elements(By.CSS_SELECTOR, ".metrics .metric")) == 7
    browser.get(https_server + "/analytics/data-quality?weeks=1")
    WebDriverWait(browser, 15).until(
        lambda b: b.find_elements(By.CSS_SELECTOR, '[data-chart="reminder-completions"] svg')
    )
    assert len(browser.find_elements(By.CSS_SELECTOR, ".metrics .metric")) == 8
    assert "Compliance by engineer and week" in browser.find_element(By.TAG_NAME, "main").text
    browser.get(https_server + "/analytics/schedule")
    WebDriverWait(browser, 15).until(
        lambda b: b.find_elements(By.CSS_SELECTOR, '[data-chart="schedule-staffing"] svg')
    )
    assert len(browser.find_elements(By.CSS_SELECTOR, ".metrics .metric")) == 2
    assert "Upcoming leave" in browser.find_element(By.TAG_NAME, "main").text
    browser.get(https_server + "/analytics/skills")
    WebDriverWait(browser, 15).until(
        lambda b: b.find_elements(By.CSS_SELECTOR, '[data-chart="skill-coverage"] svg')
    )
    assert len(browser.find_elements(By.CSS_SELECTOR, ".metrics .metric")) == 5
    assert "Biggest gaps to target" in browser.find_element(By.TAG_NAME, "main").text
    browser.get(https_server + f"/analytics/certifications?team={employee.team_id}")
    WebDriverWait(browser, 15).until(
        lambda b: len(b.find_elements(By.CSS_SELECTOR, '[data-chart^="certification-"] svg')) == 2
    )
    assert browser.execute_script(
        "return Array.from(document.querySelectorAll('[data-chart^=\"certification-\"] svg'))"
        ".every(s=>s.getBoundingClientRect().width>100 && s.getBoundingClientRect().height>200)"
    )
    assert "BROWSER-1" in browser.find_element(By.TAG_NAME, "main").text
    Select(browser.find_element(By.NAME, "partner")).select_by_value("no")
    browser.find_element(By.CSS_SELECTOR, "form.filters button").click()
    WebDriverWait(browser, 15).until(lambda b: "partner=no" in b.current_url)
    assert browser.find_element(By.CSS_SELECTOR, ".metrics .metric .value").text == "0"
    assert "BROWSER-1" not in browser.find_element(By.TAG_NAME, "main").text
    browser.get(https_server + "/analytics/engineer-360")
    selection = browser.find_element(By.CSS_SELECTOR, 'form[aria-label="Engineer 360 filters"]')
    Select(selection.find_element(By.NAME, "engineer")).select_by_value(str(employee.pk))
    selection.find_element(By.TAG_NAME, "button").click()
    WebDriverWait(browser, 15).until(
        lambda b: "Engineer 360 - " + employee.full_name in b.find_element(By.TAG_NAME, "h1").text
    )
    browser.find_element(By.ID, "scorecard-previous").click()
    WebDriverWait(browser, 15).until(lambda b: f"engineer={employee.pk}" in b.current_url)
    assert employee.full_name in browser.find_element(By.TAG_NAME, "h1").text
    browser.get(https_server + f"/console/leave/{leave.pk}")
    Select(browser.find_element(By.NAME, "action")).select_by_value("approve")
    browser.find_element(By.CSS_SELECTOR, "form button").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/review"))
    schedule = ScheduleDay.objects.get(engineer=employee, date=leave_day)
    assert schedule.source == "leave_approval" and schedule.availability == "annual_leave"
    browser.get(https_server + f"/console/calendar?team={employee.team_id}&date={leave_day}&day={leave_day}")
    assert (
        "Staffing by team"
        in browser.find_element(By.ID, "roster-title")
        .find_element(By.XPATH, "..")
        .find_element(By.XPATH, "..")
        .text
    )
    calendar_cell = f'a.cell[href*="engineer={actors["peer_profile"].pk}"][href*="date={leave_day}"]'
    browser.find_element(By.CSS_SELECTOR, calendar_cell).click()
    WebDriverWait(browser, 15).until(
        lambda b: b.switch_to.active_element.get_attribute("id") == "schedule-cell-title"
    )
    calendar_editor = browser.find_element(By.ID, "calendar-editor")
    Select(calendar_editor.find_element(By.NAME, "availability")).select_by_value("remote")
    calendar_editor.find_element(By.NAME, "planned_hours").clear()
    calendar_editor.find_element(By.NAME, "planned_hours").send_keys("7")
    calendar_editor.find_element(By.TAG_NAME, "button").click()
    WebDriverWait(browser, 15).until(EC.url_contains("/console/calendar?"))
    assert "Staffing by team" in browser.find_element(By.TAG_NAME, "main").text
    assert ScheduleDay.objects.get(engineer=actors["peer_profile"], date=leave_day).planned_hours == 7
    browser.get(https_server + f"/console/schedule?team={employee.team_id}&date={leave_day}")
    assert "Leave approval" in browser.find_element(By.TAG_NAME, "main").text
    cell_selector = f'a.cell[href*="engineer={actors["peer_profile"].pk}"][href*="date={leave_day}"]'
    browser.find_element(By.CSS_SELECTOR, cell_selector).click()
    WebDriverWait(browser, 15).until(
        lambda b: b.switch_to.active_element.get_attribute("id") == "schedule-cell-title"
    )
    editor = browser.find_element(By.ID, "schedule-cell-form")
    Select(editor.find_element(By.NAME, "availability")).select_by_value("remote")
    editor.find_element(By.NAME, "planned_hours").clear()
    editor.find_element(By.NAME, "planned_hours").send_keys("6")
    editor.find_element(By.NAME, "notes").send_keys("Fictional planner handover.")
    editor.find_element(By.TAG_NAME, "button").click()
    WebDriverWait(browser, 15).until(
        EC.text_to_be_present_in_element((By.CSS_SELECTOR, cell_selector), "Remote")
    )
    planned = ScheduleDay.objects.get(engineer=actors["peer_profile"], date=leave_day)
    assert planned.planned_hours == 6 and planned.notes == "Fictional planner handover."
    assert "Schedule planner" in browser.find_element(By.TAG_NAME, "h1").text
    planner = browser.find_element(By.CSS_SELECTOR, "form[method=post]")
    Select(planner.find_element(By.NAME, "team")).select_by_value(str(employee.team_id))
    set_date(browser, "date", leave_day, root=planner)
    Select(planner.find_element(By.NAME, "action")).select_by_value("publish")
    planner.find_element(By.TAG_NAME, "button").click()
    WebDriverWait(browser, 15).until(
        lambda b: "Schedule publication queued." in b.find_element(By.TAG_NAME, "main").text
    )
    drain_jobs()
    assert JobRun.objects.get(job_code="F8").status == "succeeded"
    expected_users = {employee.user_id, peer.pk, manager.pk}
    assert set(Notification.objects.filter(kind="N7").values_list("user_id", flat=True)) == expected_users
    browser.get(https_server + "/console/quality-scores?new=1")
    Select(browser.find_element(By.NAME, "engineer")).select_by_value(str(employee.pk))
    set_date(browser, "month", timezone.now().date().replace(day=1))
    fill(browser, "csat_pct", 95)
    fill(browser, "csat_responses", 20)
    fill(browser, "audits", 0)
    browser.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    WebDriverWait(browser, 15).until(EC.url_to_be(https_server + "/console/quality-scores"))
    quality = QualityScore.objects.get(engineer=employee)
    assert quality.csat_pct == 95
    browser.get(https_server + f"/console/skills?skill={skill.pk}&engineer={employee.pk}")
    assert "Single point of failure" in browser.find_element(By.TAG_NAME, "main").text
    browser.find_element(By.CSS_SELECTOR, "details summary").click()
    fill(browser, "validated_level", 3)
    fill(browser, "target_level", 3)
    fill(browser, "evidence", "Observed independent troubleshooting.")
    browser.find_element(By.CSS_SELECTOR, "form button:not(.filters button)").click()
    rating.refresh_from_db()
    assert rating.validated_level == 3 and rating.validated_by_id == manager.pk
    browser.get(https_server + "/console/skills")
    assert "2 / 2 proficient" in browser.find_element(By.TAG_NAME, "main").text
    assert "Single point of failure" not in browser.find_element(By.TAG_NAME, "main").text
    browser.get(https_server + f"/console/engineers/{employee.pk}?tab=skills")
    assert_no_horizontal_overflow(browser)
    browser.find_element(By.CSS_SELECTOR, 'a[data-hx-target="#engineer-skill-editor"]').click()
    WebDriverWait(browser, 15).until(
        lambda b: b.switch_to.active_element.get_attribute("id") == "matrix-cell-title"
    )
    skill_editor = browser.find_element(By.ID, "engineer-skill-editor")
    skill_editor.find_element(By.CSS_SELECTOR, "details summary").click()
    fill(browser, "development_action", "Fictional shared investigation practice.")
    skill_editor.find_element(By.CSS_SELECTOR, "form button").click()
    WebDriverWait(browser, 15).until(
        EC.text_to_be_present_in_element((By.TAG_NAME, "main"), "Fictional shared investigation practice.")
    )
    rating.refresh_from_db()
    assert rating.development_action == "Fictional shared investigation practice."
    assert_no_horizontal_overflow(browser)
    assert f"/console/engineers/{employee.pk}?tab=skills" in browser.current_url
    browser.get(https_server + "/console/promotion")
    form = browser.find_element(By.XPATH, f"//form[input[@name='evidence'][@value='{evidence.pk}']]")
    form.find_element(By.CSS_SELECTOR, "button[value=accept]").click()
    evidence.refresh_from_db()
    assert evidence.status == "accepted" and Repository.readiness(employee, today)["percent"] > before
    panel = browser.find_element(By.XPATH, f"//form[input[@name='engineer'][@value='{employee.pk}']]")
    panel.find_element(By.XPATH, "..").find_element(By.TAG_NAME, "summary").click()
    set_date(browser, "panel_date", today + timedelta(days=7))
    panel.find_element(By.TAG_NAME, "button").click()
    WebDriverWait(browser, 15).until(
        lambda b: "Panel pack prepared." in b.find_element(By.TAG_NAME, "main").text
    )
    pack = CoachingNote.objects.get(engineer=employee, type="development_plan")
    assert pack.shared_with_engineer is False and "walkthrough" in pack.summary
    sign_out(browser, https_server)
    sign_in(browser, https_server, employee.user, employee_secret)
    browser.get(https_server + f"/my/scorecard?mode=month&date={quality.month}")
    assert "95.0%" in browser.find_element(By.TAG_NAME, "main").text
    browser.get(https_server + "/my/growth")
    assert "Panel pack" not in browser.find_element(By.TAG_NAME, "main").text
    sign_out(browser, https_server)
    sign_in(browser, https_server, peer, peer_secret)
    browser.get(https_server + f"/team/schedule?team={employee.team_id}&date={leave_day}")
    cells = browser.find_elements(By.CSS_SELECTOR, "tr")
    employee_row = next(row for row in cells if employee.full_name in row.text)
    assert "Away" in employee_row.text
    assert "Annual leave" not in browser.page_source and "annual_leave" not in browser.page_source
    assert_denied(browser, https_server + f"/console/coaching/{pack.pk}", 403)


def test_authenticated_zap_passive_baseline(https_server, actors, signed_client, settings, tmp_path):
    from scripts.zap_baseline import baseline

    base = os.environ.get("ZAP_TOOLING_BASE")
    if not base:
        pytest.fail("Set ZAP_TOOLING_BASE to the verified portable Java/ZAP tooling directory.")
    tools = Path(base)
    client = signed_client(actors["manager"])
    result = baseline(
        Path(os.environ["JAVA_BINARY"])
        if os.environ.get("JAVA_BINARY")
        else tools / "java" / "jdk21.0.13_0" / "bin" / "java.exe",
        tools / "zap" / "zap-2.17.0.jar",
        tmp_path / "zap-home",
        https_server + "/console",
        settings.SESSION_COOKIE_NAME + "=" + client.cookies[settings.SESSION_COOKIE_NAME].value,
        Path("artifacts") / "zap-baseline.json",
    )
    assert result["status"] == "passed" and result["urls"] > 5
    config = ElementTree.parse(tmp_path / "zap-home" / "config.xml").getroot()
    for setting in (
        "checkForUpdates",
        "downloadNewRelease",
        "checkAddonUpdates",
        "installAddonUpdates",
        "installScannerRules",
    ):
        assert config.findtext(f"start/{setting}") == "false"
