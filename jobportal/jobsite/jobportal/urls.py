from django.urls import path
from . import views

urlpatterns = [
    path('', views.job_search, name='job_search'),
    path('web-scrape/', views.web_scrape, name='web_scrape'),
    path('run-scraper/', views.run_scraper, name='run_scraper'),
    path('get-scrape-log/', views.get_scrape_log, name='get_scrape_log'),
    path('download/', views.download_results, name='download_results'),
]