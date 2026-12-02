from django.apps import AppConfig


class MonitorsConfig(AppConfig):
  default_auto_field = 'django.db.models.BigAutoField'
  name = 'monitors'

  def ready(self):
    try:
      from django_q.models import Schedule

      # Create the schedule automatically if it doesn't already exist
      if not Schedule.objects.filter(
          func='monitors.tasks.run_all_checks'
      ).exists():
        Schedule.objects.create(
            func='monitors.tasks.run_all_checks',
            schedule_type=Schedule.MINUTES,
            minutes=5,
            repeats=-1,
            name='PulseAI Automated Checks',
        )
    except Exception:
      # Prevents errors during initial migrations before database tables exist
      pass