from django.utils import timezone
from django.contrib.auth import get_user_model
from .labels import UserRelatedField, user_label
from .roles import role, ADMIN, WORKER, APPLICANT
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from .models import Ticket, TicketCategory, Comment, TicketEvent

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model=TicketCategory
        fields='__all__'

class TicketSerializer(serializers.ModelSerializer):
    assignee = UserRelatedField(label='Исполнитель', queryset=get_user_model().objects.all(), required=False, allow_null=True)
    overdue=serializers.SerializerMethodField(label='Просрочено')
    assignee_name=serializers.SerializerMethodField(label='Имя исполнителя')
    def get_assignee_name(self, obj):
        return user_label(obj.assignee) if obj.assignee else None
    class Meta:
        model=Ticket
        fields='__all__'
        read_only_fields=('applicant','created_at','updated_at','overdue')
    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        current_role = role(request.user) if request else None
        instance = self.instance if isinstance(self.instance, Ticket) else None
        fields['assignee'].read_only = True  # Назначение выполняется отдельным действием.
        if instance is None or current_role == APPLICANT:
            fields['status'].read_only = True
        if instance is not None and instance.status == Ticket.Status.CLOSED:
            for name in ('category', 'subject', 'description', 'priority', 'assignee', 'response_due'):
                fields[name].read_only = True
        return fields

    def get_overdue(self,obj):
        return obj.status == 'new' and obj.response_due < timezone.now()

    def validate(self, attrs):
        user = self.context['request'].user
        current_role = role(user)
        submitted = set(self.initial_data)
        if 'assignee' in submitted:
            raise PermissionDenied('Назначение выполняется отдельным действием.')
        if 'applicant' in submitted:
            raise PermissionDenied('Заявитель устанавливается сервером.')
        if 'response_due' in attrs and attrs['response_due'] < (self.instance.created_at if self.instance else timezone.now()):
            raise serializers.ValidationError({'response_due': 'Срок не может быть раньше создания обращения.'})
        if not self.instance:
            if current_role != APPLICANT:
                raise PermissionDenied('Создать обращение может заявитель.')
            if self.initial_data.get('status', Ticket.Status.NEW) != Ticket.Status.NEW:
                raise serializers.ValidationError({'status': 'Начальный статус — новая.'})
            return attrs
        old = self.instance.status
        if current_role == APPLICANT:
            if old != Ticket.Status.NEW or submitted - {'subject', 'description'}:
                raise PermissionDenied('Заявитель может изменить только тему и описание нового обращения.')
        elif current_role == WORKER:
            if self.instance.assignee_id != user.id or submitted - {'status'}:
                raise PermissionDenied('Исполнитель может менять только статус назначенного обращения.')
        elif current_role != ADMIN:
            raise PermissionDenied('Нет прав на изменение.')
        if old == Ticket.Status.CLOSED and (current_role != ADMIN or submitted != {'status'}):
            raise serializers.ValidationError({'status':'Закрытое обращение сначала нужно переоткрыть администратору.'})
        new = attrs.get('status', old)
        allowed = {('new','in_progress'), ('in_progress','closed')}
        if current_role == ADMIN:
            allowed.add(('closed','in_progress'))
        if new != old and (old,new) not in allowed:
            raise serializers.ValidationError({'status':'Недопустимый переход.'})
        return attrs

class CommentSerializer(serializers.ModelSerializer):
    author_name=serializers.SerializerMethodField(label='Автор')
    def get_author_name(self, obj): return user_label(obj.author)
    class Meta:
        model=Comment
        fields=('id','ticket','author','author_name','text','created_at')
        read_only_fields=('ticket','author','created_at')

class EventSerializer(serializers.ModelSerializer):
    user_name=serializers.SerializerMethodField()
    old_assignee_name=serializers.SerializerMethodField()
    new_assignee_name=serializers.SerializerMethodField()
    def get_user_name(self, obj): return user_label(obj.user)
    def get_old_assignee_name(self, obj): return user_label(obj.old_assignee) if obj.old_assignee else None
    def get_new_assignee_name(self, obj): return user_label(obj.new_assignee) if obj.new_assignee else None
    class Meta:
        model=TicketEvent
        fields='__all__'
        read_only_fields=('id','ticket','user','old_status','new_status','created_at')
