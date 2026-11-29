from django import template

from teamscorecard.rules.display import bullet, label, metric

register = template.Library()
register.filter("kpi_label", label)
register.filter("metric", metric)
register.filter("bullet", bullet)
