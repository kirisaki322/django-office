from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework import serializers

from .forms import EmployeeDeskForm
from .models import Employee, EmployeeSkill, Skill


class EmployeeFilters(serializers.Serializer):
    min_tenure = serializers.IntegerField(min_value=0, required=False)
    max_tenure = serializers.IntegerField(min_value=0, required=False)

    def validate(self, attrs):
        minimum = attrs.get('min_tenure', 0)
        if minimum > attrs.get('max_tenure', minimum):
            raise serializers.ValidationError({'max_tenure': 'Укажите значение не меньше min_tenure.'})
        return attrs


class EmployeeCardSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='__str__', read_only=True)
    skills = serializers.SlugRelatedField(many=True, read_only=True, slug_field='name')
    tenure_days = serializers.IntegerField(read_only=True)
    cover = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = ['id', 'name', 'skills', 'tenure_days', 'cover']

    def get_cover(self, employee) -> str | None:
        if employee.cover_photos:
            return reverse('employee_cover', args=[employee.pk])
        return None


class SkillGradeSerializer(serializers.Serializer):
    skill = serializers.PrimaryKeyRelatedField(queryset=Skill.objects.all())
    name = serializers.CharField(source='skill.name', read_only=True)
    level = serializers.IntegerField(min_value=1, max_value=10)


class EmployeeDetailSerializer(EmployeeCardSerializer):
    gender = serializers.CharField(source='get_gender_display', read_only=True)
    skill_levels = SkillGradeSerializer(source='employeeskill_set', many=True, read_only=True)
    desk_number = serializers.CharField(source='workplace.desk_number', read_only=True, default=None)
    gallery = serializers.SerializerMethodField()

    class Meta(EmployeeCardSerializer.Meta):
        fields = EmployeeCardSerializer.Meta.fields + [
            'gender', 'position', 'hired_on', 'skill_levels', 'desk_number', 'gallery',
        ]

    def get_gallery(self, employee) -> list[dict]:
        return [
            {'position': photo.position, 'url': reverse('api:employee-photo', args=[employee.pk, photo.pk])}
            for photo in list(employee.photos.all())[1:]
        ]


class EmployeeWriteSerializer(serializers.ModelSerializer):
    skill_levels = SkillGradeSerializer(source='employeeskill_set', many=True, required=False)

    class Meta:
        model = Employee
        fields = [
            'id', 'user', 'full_name', 'patronymic', 'gender', 'description',
            'email', 'position', 'hired_on', 'workplace', 'skill_levels',
        ]

    def validate_skill_levels(self, grades):
        if len({grade['skill'].pk for grade in grades}) != len(grades):
            raise serializers.ValidationError('Каждый навык можно указать один раз.')
        return grades

    def create(self, validated_data):
        return self.persist(Employee(), validated_data)

    def update(self, instance, validated_data):
        return self.persist(instance, validated_data)

    @transaction.atomic
    def persist(self, employee, data):
        grades = data.pop('employeeskill_set', None)
        for field, value in data.items():
            setattr(employee, field, value)
        try:
            employee.full_clean()
            employee.save()
        except ModelValidationError as error:
            raise serializers.ValidationError(
                error.message_dict if hasattr(error, 'message_dict') else {'workplace': error.messages}
            ) from error
        except IntegrityError as error:
            raise serializers.ValidationError('Данные конфликтуют с существующей записью.') from error
        if grades is not None:
            employee.employeeskill_set.all().delete()
            EmployeeSkill.objects.bulk_create([EmployeeSkill(employee=employee, **grade) for grade in grades])
        return employee


class EmployeeMoveSerializer(serializers.Serializer):
    workplace = serializers.IntegerField(min_value=1, allow_null=True)

    def validate(self, attrs):
        if set(self.initial_data) != {'workplace'}:
            raise serializers.ValidationError('Разрешено передавать только поле workplace.')
        form = EmployeeDeskForm(
            {'workplace': attrs['workplace']}, instance=self.instance,
        )
        if not form.is_valid():
            raise serializers.ValidationError(form.errors)
        attrs['workplace'] = form.cleaned_data['workplace']
        return attrs

    def update(self, instance, validated_data):
        instance.workplace = validated_data['workplace']
        try:
            instance.save(update_fields=['workplace'])
        except ModelValidationError as error:
            raise serializers.ValidationError({'workplace': error.messages}) from error
        except IntegrityError as error:
            raise serializers.ValidationError({'workplace': 'Рабочее место уже занято.'}) from error
        return instance
