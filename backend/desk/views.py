from django.db import transaction
from django.contrib.auth import get_user_model
from .labels import UserChoiceField
from .roles import role, APPLICANT, WORKER, ADMIN
from django.db.models import Q
from django.utils import timezone
from django_filters import rest_framework as filters
from rest_framework import permissions, viewsets, mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from .models import Ticket, TicketCategory, TicketEvent
from .serializers import TicketSerializer, CategorySerializer, CommentSerializer, EventSerializer

class UserChoiceFilter(filters.ModelChoiceFilter):
    field_class = UserChoiceField

class TicketFilter(filters.FilterSet):
    assignee = UserChoiceFilter(label='Исполнитель', queryset=get_user_model().objects.all())
    overdue=filters.TypedChoiceFilter(label='Просрочено', choices=(('true','Да'),('false','Нет')), coerce=lambda v:v=='true', method='filter_overdue')
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, label in {'status':'Статус', 'category':'Категория', 'priority':'Приоритет', 'assignee':'Исполнитель'}.items():
            self.filters[name].label = label
    def filter_overdue(self,qs,name,value):
        q=Q(status='new',response_due__lt=timezone.now())
        return qs.filter(q if value else ~q)
    class Meta:
        model=Ticket
        fields=('status','category','priority','assignee','overdue')

class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset=TicketCategory.objects.all().order_by('id')
    serializer_class=CategorySerializer

class TicketViewSet(viewsets.ModelViewSet):
    serializer_class=TicketSerializer
    def get_serializer_class(self):
        if self.action == 'comments':
            return CommentSerializer
        return super().get_serializer_class()
    filterset_class=TicketFilter
    search_fields=('subject',)
    http_method_names=['get','post','patch','put','head','options']
    def get_queryset(self):
        qs=Ticket.objects.select_related('category','applicant','assignee').order_by('-created_at','-id')
        user=self.request.user
        current_role=role(user)
        if current_role == ADMIN: return qs
        if current_role == WORKER: return qs.filter(assignee=user)
        if current_role == APPLICANT: return qs.filter(applicant=user)
        return qs.none()
    def perform_create(self,serializer): serializer.save(applicant=self.request.user)
    @transaction.atomic
    def update(self,request,*args,**kwargs):
        instance=self.get_queryset().select_for_update().get(pk=self.get_object().pk)
        if not (role(request.user) == ADMIN or (role(request.user) == WORKER and instance.assignee_id == request.user.id) or (role(request.user) == APPLICANT and instance.applicant_id == request.user.id)):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied()
        serializer=self.get_serializer(instance,data=request.data,partial=kwargs.pop('partial',False))
        serializer.is_valid(raise_exception=True)
        old=instance.status
        ticket=serializer.save()
        if old != ticket.status: TicketEvent.objects.create(ticket=ticket,user=request.user,old_status=old,new_status=ticket.status)
        return Response(serializer.data)
    @action(detail=False, methods=['get'])
    def summary(self, request):
        from django.db.models import Count
        qs = self.filter_queryset(self.get_queryset())
        return Response({'statuses': list(qs.values('status').annotate(count=Count('id'))), 'priorities': list(qs.values('priority').annotate(count=Count('id')))})

    @action(detail=True,methods=['get','post'])
    def comments(self,request,pk=None):
        ticket=self.get_object()
        if request.method=='GET':
            return Response(CommentSerializer(ticket.comments.select_related('author').order_by('created_at'),many=True).data)
        if ticket.status=='closed': raise ValidationError({'detail':'Закрытое обращение нельзя комментировать.'})
        if 'author' in request.data:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Автор определяется сервером.')
        serializer=CommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(ticket=ticket,author=request.user)
        return Response(serializer.data,status=status.HTTP_201_CREATED)
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def assign(self,request,pk=None):
        from rest_framework.exceptions import PermissionDenied
        from django.contrib.auth import get_user_model
        if role(request.user) != ADMIN:
            raise PermissionDenied('Назначение доступно только администратору.')
        ticket = self.get_queryset().select_for_update().get(pk=self.get_object().pk)
        if ticket.status == Ticket.Status.CLOSED:
            raise ValidationError({'detail':'Закрытое обращение сначала нужно переоткрыть.'})
        user_id = request.data.get('assignee')
        if user_id is None:
            assignee = None
        else:
            try:
                assignee = get_user_model().objects.get(pk=user_id, is_active=True, groups__name=WORKER)
            except (get_user_model().DoesNotExist, ValueError, TypeError):
                raise ValidationError({'assignee':'Выберите действующего исполнителя.'})
        old = ticket.assignee
        if old != assignee:
            ticket.assignee = assignee
            ticket.save(update_fields=['assignee','updated_at'])
            TicketEvent.objects.create(ticket=ticket,user=request.user,kind='assignment',old_assignee=old,new_assignee=assignee)
        return Response(self.get_serializer(ticket).data)

    @action(detail=True,methods=['get'])
    def events(self,request,pk=None):
        ticket=self.get_object()
        return Response(EventSerializer(ticket.events.select_related('user','old_assignee','new_assignee').order_by('created_at','id'),many=True).data)
