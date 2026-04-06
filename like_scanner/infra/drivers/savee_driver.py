import logging
import pickle
import tempfile
import time
import re
import os
import json

from like_scanner.config import settings
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.remote.webdriver import WebDriver
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

logger = logging.getLogger('like_scanner.infra.drivers.savee_driver')

def init_driver():
    logger.info("Инициализация Selenium-драйвера для Savee в headless-режиме...")

    options = Options()
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    temp_profile_dir = tempfile.mkdtemp(prefix="savee_profile_")
    options.add_argument(f"--user-data-dir={temp_profile_dir}")
    logger.info(f"Создан временный профиль для Chrome: {temp_profile_dir}")

    user_agent = getattr(settings, "USER_AGENT", None)
    if user_agent:
        options.add_argument(f"--user-agent={user_agent}")
        logger.info(f"User-Agent установлен: {user_agent}")
    else:
        logger.warning("USER_AGENT не указан в настройках, используется по умолчанию")

    try:
        driver = webdriver.Chrome(options=options)
    except Exception as e:
        logger.error(f"Ошибка запуска WebDriver: {e}")
        raise

    logger.info("WebDriver успешно запущен.")

    if "login" in driver.current_url.lower() or "login" in driver.page_source.lower() or not driver.get_cookies():
        logger.info("Не авторизован - запускаем perform_savee_login()")
        login_result = perform_savee_login(driver)
        logger.info(f"Результат авторизации: {login_result}")
    else:
        logger.info("Авторизация подтверждена - cookies активны")

    state_path = getattr(settings, "STATE_PATH_SAVEE", None)
    cookies = []

    if state_path and os.path.exists(state_path):
        try:
            with open(state_path, "rb") as cookie_file:
                cookies = pickle.load(cookie_file)
                if not cookies:
                    raise ValueError("Файл cookies пустой")
        except (EOFError, ValueError, pickle.UnpicklingError) as e:
            logger.warning(f"Файл cookies пустой или повреждён: {e}. Удаляем его.")
            try:
                os.remove(state_path)
            except Exception as remove_error:
                logger.error(f"Не удалось удалить повреждённый файл cookies: {remove_error}")
            cookies = []

    if cookies:
        try:
            driver.get("https://savee.it")
            for cookie in cookies:
                cookie_data = cookie.copy()
                cookie_data.pop("sameSite", None)
                cookie_data.pop("priority", None)
                try:
                    driver.add_cookie(cookie_data)
                except Exception as e:
                    logger.warning(f"Не удалось добавить cookie {cookie_data.get('name')}: {e}")
            driver.refresh()
            logger.info("Cookies успешно загружены и применены.")
        except Exception as e:
            logger.warning(f"Ошибка применения cookies: {e}")
    else:
        logger.warning("Cookies отсутствуют или повреждены. Переход к авторизации.")
        if ("login" in driver.current_url.lower()) or ("login" in driver.page_source.lower()):
            logger.info("Попытка авторизации через magic-link Savee")
            magic_status = perform_savee_login(driver)
            if magic_status.get("status") == "success":
                logger.info("Авторизация через magic-link прошла успешно.")
            else:
                logger.error(f"Авторизация не удалась: {magic_status.get('message')}")

    return driver

def perform_savee_login(driver, login_url: str | None = None) -> dict:
    if login_url is None:
        login_url = getattr(settings, "STATE_PATH_SAVEE_URL", None)
    if not login_url:
        logger.error("STATE_PATH_SAVEE_URL not provided; cannot perform Savee login.")
        return {"status": "error", "message": "Magiclink not provided"}

    logger.info(f"Переход на страницу авторизации: {login_url}")
    try:
        driver.get(login_url)
    except Exception as e:
        logger.error(f"Не удалось открыть страницу логина: {e}")
        return {"status": "error", "message": f"Ошибка открытия {login_url}: {e}"}

    time.sleep(5)
    current_url = driver.current_url
    imgs = driver.find_elements(By.TAG_NAME, "img")

    if "login" not in current_url.lower() and len(imgs) > 0:
        logger.info(f"Авторизация успешна, текущий URL: {current_url}")
        state_path = getattr(settings, "STATE_PATH_SAVEE", None)
        cookies = driver.get_cookies()
        logger.debug(f"[DEBUG] Cookies перед сохранением: {cookies}")
        if state_path:
            try:
                os.makedirs(os.path.dirname(state_path), exist_ok=True)
                with open(state_path, "wb") as cookie_file:
                    pickle.dump(cookies, cookie_file)
                logger.info(f"Cookies сохранены в файл: {state_path}")
            except Exception as e:
                logger.error(f"Ошибка при сохранении cookies в {state_path}: {e}")
        else:
            logger.warning("STATE_PATH_SAVEE не задан, cookies не сохранены на диск.")
        return {"status": "success", "message": "Login successful"}
    else:
        logger.error(f"Авторизация не удалась. Текущий URL: {current_url}")
        return {"status": "error", "message": "Login failed or not authenticated"}


def get_profile_key(profile_url: str):
    username = profile_url.rstrip('/').split('/')[-1]
    return username

def get_snapshot_filename(profile_url: str):
    username = get_profile_key(profile_url)
    posts_file = f"savee_posts_{username}.json"
    index_file = f"current_index_{username}.txt"
    return posts_file, index_file

def save_post_pairs(post_pairs, filename):
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(post_pairs, f, ensure_ascii=False, indent=2)

def load_post_pairs(filename):
    if os.path.exists(filename):
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

def save_current_index(idx, filename):
    with open(filename, "w") as f:
        f.write(str(idx))

def load_current_index(filename):
    if os.path.exists(filename):
        with open(filename, "r") as f:
            return int(f.read())
    return 0

def collect_posts_and_thumbnails_fast(driver, profile_url, max_scrolls=40, sleep_time=1.2):
    driver.get(profile_url)
    time.sleep(2)
    pairs = []
    seen = set()
    for scroll in range(max_scrolls):
        imgs = driver.find_elements(By.CSS_SELECTOR, 'a[href*="/i/"] img[src*="savee-cdn.com"]')
        print(f"[DEBUG] Найдено {len(imgs)} img на скролле {scroll+1}")
        for img in imgs:
            try:
                image_url = img.get_attribute("src").split("?")[0]
                parent_a = img.find_element(By.XPATH, "./ancestor::a[contains(@href, '/i/')]")
                post_url = parent_a.get_attribute("href")
                if post_url and image_url and post_url not in seen:
                    pairs.append({"post_url": post_url, "image_url": image_url})
                    seen.add(post_url)
            except Exception:
                continue
        driver.execute_script("window.scrollBy(0, 2000);")
        time.sleep(sleep_time)
        # Останавливаемся если на 6 скроллов подряд новых нет
        if scroll > 6 and len(seen) == len(pairs):
            break
    print(f"[SNAPSHOT] Собрано {len(pairs)} пар post_url + image_url")
    return pairs


def parse_savee_profile(driver, profile_url, min_likes=25, index=None):
    posts_file, index_file = get_snapshot_filename(profile_url)
    post_pairs = load_post_pairs(posts_file)

    # Если нужно обновить посты — обновляем!
    if not post_pairs or (index is not None and index >= len(post_pairs)):
        print(f"[SNAPSHOT] Обновляю список постов для профиля {profile_url}")
        post_pairs = collect_posts_and_thumbnails_fast(driver, profile_url)
        save_post_pairs(post_pairs, posts_file)
        # Обнуляем индекс если внешний индекс не передан
        current_index = index if index is not None else 0
        save_current_index(current_index, index_file)
    else:
        # Выбираем актуальный индекс (приоритет у index)
        current_index = index if index is not None else load_current_index(index_file)

    if not post_pairs:
        print(f"[ERROR] Не удалось собрать посты на профиле {profile_url}")
        return None

    # Защита от выхода за границы списка
    if current_index >= len(post_pairs):
        print(f"[ERROR] Индекс {current_index} вне диапазона постов ({len(post_pairs)}).")
        return None

    pair = post_pairs[current_index]
    post_url = pair.get("post_url")
    image_url = pair.get("image_url")
    saves = 0

    driver.get(post_url)
    time.sleep(1.5)
    try:
        btn = driver.find_element(By.CSS_SELECTOR, 'button[title*="Save"]')
        import re
        saves_raw = btn.get_attribute("title").split(" ")[0]
        saves_str = re.sub(r"[^\d]", "", saves_raw)
        saves = int(saves_str) if saves_str else 0
        print(f"[DEBUG] saves_raw={saves_raw!r}, saves_str={saves_str!r}, saves={saves}")
    except Exception as e:
        print(f"[ERROR] Не удалось получить количество лайков: {e}")
        saves = 0

    print(f"[CHECK] {profile_url} — индекс {current_index}: {post_url} (лайков: {saves})")
    save_current_index(current_index + 1, index_file)

    if saves >= min_likes:
        return {
            "index": current_index,
            "post_url": post_url,
            "image_url": image_url,
            "saves": saves
        }
    else:
        print(f"[SKIP] Недостаточно лайков.")
        return None
