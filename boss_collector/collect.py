from __future__ import annotations

import argparse
import random
import time
from dataclasses import dataclass

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, sync_playwright
from sqlalchemy import select

from .config import settings
from .database import SessionLocal, init_schema
from .models import SearchTask
from .repository import create_run, finish_run, fingerprint_job, upsert_job_snapshot


EXTRACT_CARDS_SCRIPT = r"""
() => {
  const selectors = [
    '.job-card-wrapper',
    'li.job-card-wrapper',
    '.job-list-box li',
    '[class*="job-card"]'
  ];
  const seen = new Set();
  const cards = [];
  for (const selector of selectors) {
    for (const node of document.querySelectorAll(selector)) {
      if (seen.has(node)) continue;
      seen.add(node);
      const rect = node.getBoundingClientRect();
      if (rect.width < 160 || rect.height < 40) continue;
      cards.push(node);
    }
  }
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const text = (root, selector) => {
    const el = root.querySelector(selector);
    return el ? clean(el.innerText || el.textContent) : '';
  };
  const firstText = (root, selectors) => {
    for (const selector of selectors) {
      const value = text(root, selector);
      if (value) return value;
    }
    return '';
  };
  const allTexts = (root, selectors) => {
    const values = [];
    for (const selector of selectors) {
      for (const el of root.querySelectorAll(selector)) {
        const value = clean(el.innerText || el.textContent);
        if (value && !values.includes(value)) values.push(value);
      }
    }
    return values;
  };
  const findTag = (values, patterns) => {
    return values.find((value) => patterns.some((pattern) => pattern.test(value))) || '';
  };
  return cards.map((card, index) => {
    const title = firstText(card, [
      '.job-name',
      '.job-title',
      '.job-card-left .name',
      '.job-card-body .name',
      'a[href*="/job_detail/"]'
    ]);
    const salary = firstText(card, ['.salary', '[class*="salary"]']);
    const location = firstText(card, ['.job-area', '.job-location', '[class*="area"]']);
    const companyName = firstText(card, [
      '.company-name',
      '.company-info .name',
      '.company-info h3',
      '[class*="company"] .name'
    ]);
    const hrName = firstText(card, [
      '.boss-name',
      '.job-boss-info .name',
      '.info-public',
      '[class*="boss"] .name'
    ]);
    const publishTime = firstText(card, [
      '.job-pub-time',
      '.publish-time',
      '.update-time',
      '[class*="pub-time"]',
      '[class*="time"]'
    ]);
    const jobLink = card.querySelector('a[href*="/job_detail/"]');
    const tags = allTexts(card, [
      '.tag-list li',
      '.tag-list span',
      '.job-card-footer li',
      '.job-card-footer span',
      '[class*="tag"] li',
      '[class*="tag"] span'
    ]);
    const companyTags = allTexts(card, [
      '.company-tag-list li',
      '.company-tag-list span',
      '.company-info .tag-list li',
      '.company-info .tag-list span'
    ]);
    const experience = findTag(tags, [/经验/, /\d+\s*-\s*\d+\s*年/, /\d+年/, /不限/]);
    const education = findTag(tags, [/本科/, /大专/, /硕士/, /博士/, /学历不限/, /高中/, /中专/]);
    const industry = companyTags[0] || '';
    const companyScale = companyTags.find((value) => /人|以上|以下|未融资|融资|上市/.test(value)) || companyTags[1] || '';
    return {
      index,
      title,
      salary,
      location,
      company_name: companyName,
      hr_name: hrName,
      publish_time_text: publishTime,
      job_url: jobLink ? jobLink.href : '',
      experience,
      education,
      industry,
      company_scale: companyScale,
      tags,
      company_tags: companyTags
    };
  }).filter((item) => item.title && item.company_name);
}
"""


@dataclass
class CollectCounters:
    total_seen: int = 0
    new_jobs: int = 0
    updated_jobs: int = 0


def extract_cards(page: Page) -> list[dict]:
    return page.evaluate(EXTRACT_CARDS_SCRIPT)


def maybe_wait_for_manual_login(page: Page, prompt_login: bool) -> None:
    if prompt_login:
        print("\n浏览器已打开。请在浏览器中完成登录/验证码，并确认列表页已正常显示。")
        input("完成后回到这里按 Enter 继续采集...")
        return
    print(f"浏览器已打开，等待 {settings.login_wait_seconds} 秒供你处理登录/验证码。")
    page.wait_for_timeout(settings.login_wait_seconds * 1000)


def human_pause() -> None:
    delay_min = max(0.2, settings.delay_min_seconds)
    delay_max = max(delay_min, settings.delay_max_seconds)
    time.sleep(random.uniform(delay_min, delay_max))


def click_next_page(page: Page) -> bool:
    selectors = [
        'a[ka="page-next"]',
        '.options-pages a.next',
        '.pagination a.next',
        'a:has-text("下一页")',
        'button:has-text("下一页")',
    ]
    for selector in selectors:
        locator = page.locator(selector)
        count = locator.count()
        for index in range(count):
            item = locator.nth(index)
            try:
                if not item.is_visible():
                    continue
                class_name = item.get_attribute("class") or ""
                disabled = item.get_attribute("disabled")
                if disabled is not None or "disabled" in class_name:
                    continue
                item.click(timeout=5000)
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=15000)
                except PlaywrightTimeoutError:
                    pass
                return True
            except PlaywrightTimeoutError:
                continue
    return False


def save_cards(task_id: int, run_id: int, cards: list[dict], start_rank: int) -> CollectCounters:
    counters = CollectCounters()
    seen_keys: set[str] = set()
    with SessionLocal() as session:
        task = session.get(SearchTask, task_id)
        from .models import CollectionRun

        run = session.get(CollectionRun, run_id)
        if task is None or run is None:
            raise RuntimeError("采集任务或运行记录不存在")
        for offset, item in enumerate(cards):
            key = fingerprint_job(
                item.get("company_name", ""),
                item.get("title", ""),
                item.get("location", ""),
                item.get("job_url", ""),
            )
            if key in seen_keys:
                continue
            seen_keys.add(key)
            result = upsert_job_snapshot(session, task, run, item, start_rank + offset)
            counters.total_seen += 1
            if result.is_new:
                counters.new_jobs += 1
            else:
                counters.updated_jobs += 1
        session.commit()
    return counters


def collect_task(task_id: int, prompt_login: bool = True) -> CollectCounters:
    init_schema()
    with SessionLocal() as session:
        task = session.get(SearchTask, task_id)
        if task is None:
            raise RuntimeError(f"任务不存在: {task_id}")
        run = create_run(session, task)
        task_url = task.search_url
        max_pages = max(1, task.max_pages or settings.default_max_pages)
        run_id = run.id

    counters = CollectCounters()
    try:
        with sync_playwright() as playwright:
            settings.browser_profile_path.mkdir(parents=True, exist_ok=True)
            launch_options = {
                "headless": settings.browser_headless,
                "viewport": {"width": 1440, "height": 960},
            }
            if settings.browser_channel:
                launch_options["channel"] = settings.browser_channel
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(settings.browser_profile_path),
                **launch_options,
            )
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(task_url, wait_until="domcontentloaded", timeout=60000)
            maybe_wait_for_manual_login(page, prompt_login)

            rank_base = 1
            for page_no in range(1, max_pages + 1):
                human_pause()
                cards = extract_cards(page)
                if not cards and page_no == 1:
                    print("当前页面没有识别到岗位卡片。请检查是否还在登录/验证码页，或页面是否加载完成。")
                    if prompt_login:
                        input("处理后按 Enter 再尝试识别...")
                    else:
                        page.wait_for_timeout(15000)
                    cards = extract_cards(page)
                page_counters = save_cards(task_id, run_id, cards, rank_base)
                counters.total_seen += page_counters.total_seen
                counters.new_jobs += page_counters.new_jobs
                counters.updated_jobs += page_counters.updated_jobs
                print(
                    f"第 {page_no} 页：识别 {len(cards)} 条，入库 {page_counters.total_seen} 条。"
                )
                rank_base += len(cards)
                if page_no >= max_pages:
                    break
                if not click_next_page(page):
                    break
            context.close()

        with SessionLocal() as session:
            from .models import CollectionRun

            run = session.get(CollectionRun, run_id)
            finish_run(
                session,
                run,
                "success",
                "采集完成",
                counters.total_seen,
                counters.new_jobs,
                counters.updated_jobs,
            )
        return counters
    except Exception as exc:
        with SessionLocal() as session:
            from .models import CollectionRun

            run = session.get(CollectionRun, run_id)
            if run is not None:
                finish_run(
                    session,
                    run,
                    "failed",
                    str(exc),
                    counters.total_seen,
                    counters.new_jobs,
                    counters.updated_jobs,
                )
        raise


def collect_enabled_tasks(prompt_login: bool = True) -> None:
    init_schema()
    with SessionLocal() as session:
        task_ids = list(
            session.scalars(select(SearchTask.id).where(SearchTask.enabled.is_(True))).all()
        )
    for task_id in task_ids:
        collect_task(task_id, prompt_login=prompt_login)


def main() -> None:
    parser = argparse.ArgumentParser(description="BOSS 半自动岗位采集")
    parser.add_argument("--task-id", type=int, help="采集指定任务")
    parser.add_argument("--all", action="store_true", help="采集所有启用任务")
    parser.add_argument("--no-prompt", action="store_true", help="不等待 Enter，按 .env 等待秒数继续")
    args = parser.parse_args()

    if not args.task_id and not args.all:
        parser.error("需要指定 --task-id 或 --all")

    if args.all:
        collect_enabled_tasks(prompt_login=not args.no_prompt)
    else:
        result = collect_task(args.task_id, prompt_login=not args.no_prompt)
        print(
            f"完成：入库 {result.total_seen} 条，新岗位 {result.new_jobs} 条，"
            f"已有岗位快照 {result.updated_jobs} 条。"
        )


if __name__ == "__main__":
    main()
