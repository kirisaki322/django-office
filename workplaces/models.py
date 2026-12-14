from django.db import models

class Workplace(models.Model):
    desk_number = models.CharField('Номер стола', max_length=32, unique=True)
    office = models.CharField('Офис', max_length=120)
    room = models.CharField('Кабинет', max_length=32)
    description = models.TextField('Дополнительная информация', blank=True)

    class Meta:
        ordering = ('desk_number',)
        verbose_name = 'рабочее место'
        verbose_name_plural = 'рабочие места'

    def __str__(self):
        return f'{self.desk_number} — {self.office}, каб. {self.room}'
