from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from jobportal.models import ScrapedJob
import threading
import pytz
from django.utils import timezone
import csv
from django.http import HttpResponse

from scraper_combined import (
    scrape_jobstreet, scrape_linkedin, get_chrome_driver, scrape_indeed, clear_scraped_jobs, log_scrape_message
)

# Mapping for fuzzy seniority search
SENIORITY_KEYWORDS = {
    "Intern": "intern",
    "Entry Level": "entry",
    "Associate": "associate",
    "Mid-Senior Level": "senior",  # You can use 'mid' if you want stricter
}

def job_search(request):
    keyword = request.GET.get('keyword', '')
    platform = request.GET.get('platform', '')
    employment_type = request.GET.get('employment_type', '')
    remote_option = request.GET.get('remote_option', '')
    seniority_level = request.GET.get('seniority_level', '')

    jobs = ScrapedJob.objects.all()
    if keyword:
        jobs = jobs.filter(job_title__icontains=keyword)
    if platform:
        jobs = jobs.filter(platform=platform)
    if employment_type:
        jobs = jobs.filter(employment_type__icontains=employment_type)
    if remote_option:
        jobs = jobs.filter(remote_option__icontains=remote_option)
    if seniority_level:
        # Use fuzzy keyword mapping
        filter_value = SENIORITY_KEYWORDS.get(seniority_level, seniority_level)
        jobs = jobs.filter(seniority_level__icontains=filter_value.lower())

    # Dashboard card data
    total_jobs = ScrapedJob.objects.count()
    total_indeed = ScrapedJob.objects.filter(platform='Indeed').count()
    total_linkedin = ScrapedJob.objects.filter(platform='LinkedIn').count()
    total_jobstreet = ScrapedJob.objects.filter(platform='JobStreet').count()
    total_hybrid = ScrapedJob.objects.filter(remote_option__icontains='hybrid').count()
    total_onsite = ScrapedJob.objects.filter(remote_option__icontains='on-site').count()
    total_remote = ScrapedJob.objects.filter(remote_option__icontains='remote').count()

    # Robust: Any variation containing "intern", "entry", "associate", or both "mid" and "senior"
    total_intern = ScrapedJob.objects.filter(seniority_level__icontains='intern').count()
    total_entry = ScrapedJob.objects.filter(seniority_level__icontains='entry').count()
    total_associate = ScrapedJob.objects.filter(seniority_level__icontains='associate').count()
    total_midsenior = ScrapedJob.objects.filter(seniority_level__icontains='mid').filter(seniority_level__icontains='senior').count()

    # Philippine time zone conversion
    PH_TZ = pytz.timezone('Asia/Manila')
    last_job = ScrapedJob.objects.order_by('-scraped_at').first()
    if last_job and last_job.scraped_at:
        scrape_time = last_job.scraped_at.astimezone(PH_TZ).strftime("%Y-%m-%d %I:%M %p")
    else:
        scrape_time = "N/A"

    context = {
        'jobs': jobs,
        'keyword': keyword,
        'platform': platform,
        'employment_type': employment_type,
        'remote_option': remote_option,
        'seniority_level': seniority_level,
        'total_jobs': total_jobs,
        'total_indeed': total_indeed,
        'total_linkedin': total_linkedin,
        'total_jobstreet': total_jobstreet,
        'total_hybrid': total_hybrid,
        'total_onsite': total_onsite,
        'total_remote': total_remote,
        'total_intern': total_intern,
        'total_entry': total_entry,
        'total_associate': total_associate,
        'total_midsenior': total_midsenior,
        'scrape_time': scrape_time,
    }
    return render(request, 'jobportal/job_search.html', context)

def web_scrape(request):
    return render(request, 'jobportal/web_scrape.html')

@csrf_exempt  # For AJAX from frontend; you may improve security later
def run_scraper(request):
    if request.method == 'POST':
        import json
        data = json.loads(request.body.decode('utf-8'))
        keywords = data.get('keywords')
        if not keywords or not isinstance(keywords, list):
            return JsonResponse({'success': False, 'error': 'No keywords provided or format is invalid.'})

        def scrape_in_thread(keywords):
            try:
                with open("scrape.log", "w", encoding="utf-8") as f:
                    pass
                clear_scraped_jobs()
                for keyword in keywords:
                    scrape_jobstreet(keyword)
                    scrape_linkedin(keyword)
                    indeed_driver = get_chrome_driver(load_cookies_from="indeed_cookies.json")
                    scrape_indeed(keyword, driver=indeed_driver)
                    indeed_driver.quit()
                log_scrape_message("Scraping completed for: " + ", ".join(keywords))
            except Exception as e:
                msg = f"Scraping error: {e}"
                print(msg)
                log_scrape_message(msg)

        threading.Thread(target=scrape_in_thread, args=(keywords,)).start()

        return JsonResponse({'success': True, 'message': f"Started scraping for: {', '.join(keywords)}"})

    return JsonResponse({'success': False, 'error': 'Invalid request method'})

def get_scrape_log(request):
    try:
        with open("scrape.log", "r", encoding="utf-8") as f:
            lines = f.readlines()[-100:]  
    except FileNotFoundError:
        lines = []
    return JsonResponse({"log": lines})

def download_results(request):
    jobs = ScrapedJob.objects.all().order_by('-scraped_at')  # Pull everything

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="all_jobs.csv"'

    writer = csv.writer(response)
    writer.writerow(['Job Title', 'Company', 'Location', 'Employment Type', 'Remote Option', 'Platform', 'Seniority Level', 'Posted Date', 'Job URL'])

    for job in jobs:
        writer.writerow([
            job.job_title,
            job.company_name,
            job.location,
            job.employment_type,
            job.remote_option,
            job.platform,
            job.seniority_level,
            job.posted_date,
            job.job_url
        ])

    return response
