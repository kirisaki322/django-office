from django.db import models

class Workplace(models.Model):
    code = models.CharField('Код места', max_length=32, unique=True)
    office = models.CharField('Офис', max_length=120)
    room = models.CharField('Кабинет', max_length=32)

    class Meta:
        ordering = ('code',)
        verbose_name = 'рабочее место'
        verbose_name_plural = 'рабочие места'

    def __str__(self):
        return f'{self.code} — {self.office}, каб. {self.room}'
