from datetime import timedelta
from django.contrib.auth.models import User, Group
from django.utils import timezone
from rest_framework.test import APITestCase
from .models import Ticket, TicketCategory, TicketEvent

class TicketTests(APITestCase):
    def setUp(self):
        self.user=User.objects.create_user('user',password='pass')
        self.worker=User.objects.create_user('worker',password='pass')
        self.admin=User.objects.create_superuser('admin',password='pass')
        self.user.groups.add(Group.objects.get(name='Заявитель'))
        self.worker.groups.add(Group.objects.get(name='Исполнитель'))
        self.cat=TicketCategory.objects.create(name='Техника')
        self.t=Ticket.objects.create(category=self.cat,subject='Проблема',description='Описание',applicant=self.user,assignee=self.worker,response_due=timezone.now()+timedelta(days=1))
        self.url=f'/api/tickets/{self.t.id}/';self.client.force_authenticate(self.worker)
    def test_list(self): self.assertEqual(self.client.get('/api/tickets/').status_code,200)
    def test_filter(self): self.assertEqual(self.client.get('/api/tickets/',{'priority':'high'}).data['count'],0)
    def test_history(self):
        self.assertEqual(self.client.patch(self.url,{'status':'in_progress'}).status_code,200)
        e=TicketEvent.objects.get();self.assertEqual((e.old_status,e.new_status,e.user),('new','in_progress',self.worker))
        self.assertEqual(len(self.client.get(self.url+'events/').data),1)
    def test_invalid_transition(self): self.assertEqual(self.client.patch(self.url,{'status':'closed'}).status_code,400)
    def test_closed_comment(self):
        self.t.status='closed';self.t.save();self.assertEqual(self.client.post(self.url+'comments/',{'text':'тест'}).status_code,400)
    def test_required_fields(self): self.assertEqual(self.client.post('/api/tickets/',{},format='json').status_code,400)
    def test_comment_author(self):
        r=self.client.post(self.url+'comments/',{'text':'тест'},format='json');self.assertEqual(r.status_code,201);self.assertEqual(r.data['author'],self.worker.id)
    def test_deadline(self): self.assertEqual(self.client.patch(self.url,{'response_due':(timezone.now()-timedelta(days=1)).isoformat()}).status_code,400)
    def test_reopen(self):
        self.t.status='closed';self.t.save();self.assertEqual(self.client.patch(self.url,{'status':'in_progress'}).status_code,400)
        self.client.force_authenticate(self.admin);self.assertEqual(self.client.patch(self.url,{'status':'in_progress'}).status_code,200)
    def test_overdue(self):
        self.t.response_due=timezone.now()-timedelta(seconds=1);self.t.save();self.assertEqual(self.client.get('/api/tickets/',{'overdue':'true'}).data['count'],1)

    def test_applicant_cannot_assign_or_change_status(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.patch(self.url, {'assignee': self.user.id}, format='json').status_code, 403)
        self.assertEqual(self.client.patch(self.url, {'status': 'in_progress'}, format='json').status_code, 403)

    def test_applicant_create_form_hides_assignment_and_status(self):
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/tickets/', HTTP_ACCEPT='text/html')
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertNotIn('name="assignee"', html.split('id="post-generic-content-form"')[0] if 'id="post-generic-content-form"' in html else html)


class PermissionTests(APITestCase):
    def setUp(self):
        self.a=User.objects.create_user('a',password='strongpass123')
        self.b=User.objects.create_user('b',password='strongpass123')
        self.worker=User.objects.create_user('w',password='strongpass123')
        self.other=User.objects.create_user('w2',password='strongpass123')
        self.admin=User.objects.create_superuser('root',password='strongpass123')
        for u in (self.a,self.b): u.groups.add(Group.objects.get(name='Заявитель'))
        for u in (self.worker,self.other): u.groups.add(Group.objects.get(name='Исполнитель'))
        self.cat=TicketCategory.objects.create(name='Доступ')
        self.t=Ticket.objects.create(category=self.cat,subject='Тема',description='Текст',applicant=self.a,assignee=self.worker,response_due=timezone.now()+timedelta(days=1))
        self.url=f'/api/tickets/{self.t.id}/'
    def auth(self,user): self.client.force_authenticate(user)
    def test_anonymous_create(self):
        count=Ticket.objects.count(); r=self.client.post('/api/tickets/',{},format='json'); self.assertEqual(r.status_code,401); self.assertEqual(Ticket.objects.count(),count)
    def test_foreign_get(self):
        self.auth(self.b); self.assertEqual(self.client.get(self.url).status_code,404)
    def test_foreign_patch(self):
        self.auth(self.b); self.assertEqual(self.client.patch(self.url,{'subject':'Подмена'},format='json').status_code,404); self.t.refresh_from_db(); self.assertEqual(self.t.subject,'Тема')
    def test_foreign_comment(self):
        self.auth(self.b); self.assertEqual(self.client.post(self.url+'comments/',{'text':'чужое'},format='json').status_code,404); self.assertEqual(self.t.comments.count(),0)
    def test_spoof_author(self):
        self.auth(self.a); r=self.client.post(self.url+'comments/',{'text':'тест','author':self.b.id},format='json'); self.assertEqual(r.status_code,403); self.assertEqual(self.t.comments.count(),0)
    def test_valid_comment(self):
        self.auth(self.a); r=self.client.post(self.url+'comments/',{'text':'тест'},format='json'); self.assertEqual(r.status_code,201); self.assertEqual(self.t.comments.get().author,self.a)
    def test_self_assign(self):
        self.auth(self.a); self.assertEqual(self.client.post(self.url+'assign/',{'assignee':self.a.id},format='json').status_code,403); self.t.refresh_from_db(); self.assertEqual(self.t.assignee,self.worker)
    def test_direct_assign(self):
        self.auth(self.admin); self.assertEqual(self.client.patch(self.url,{'assignee':self.other.id},format='json').status_code,403); self.t.refresh_from_db(); self.assertEqual(self.t.assignee,self.worker)
    def test_unassigned_worker_cannot_close(self):
        self.auth(self.other); self.assertEqual(self.client.patch(self.url,{'status':'closed'},format='json').status_code,404); self.t.refresh_from_db(); self.assertEqual(self.t.status,'new'); self.assertEqual(TicketEvent.objects.count(),0)
    def test_applicant_new_edit(self):
        self.auth(self.a); self.assertEqual(self.client.patch(self.url,{'subject':'Другая тема'},format='json').status_code,200)
    def test_applicant_cannot_edit_in_progress(self):
        self.t.status='in_progress'; self.t.save(); self.auth(self.a); self.assertEqual(self.client.patch(self.url,{'description':'Изменено'},format='json').status_code,403); self.t.refresh_from_db(); self.assertEqual(self.t.description,'Текст')
    def test_worker_status_history(self):
        self.auth(self.worker); self.assertEqual(self.client.patch(self.url,{'status':'in_progress'},format='json').status_code,200); self.assertEqual(TicketEvent.objects.get().user,self.worker)
    def test_admin_assign_history(self):
        self.auth(self.admin); r=self.client.post(self.url+'assign/',{'assignee':self.other.id},format='json'); self.assertEqual(r.status_code,200); self.t.refresh_from_db(); self.assertEqual(self.t.assignee,self.other); e=TicketEvent.objects.get(); self.assertEqual((e.kind,e.old_assignee,e.new_assignee,e.user),('assignment',self.worker,self.other,self.admin))
    def test_assign_invalid(self):
        self.auth(self.admin); self.assertEqual(self.client.post(self.url+'assign/',{'assignee':self.b.id},format='json').status_code,400); self.assertEqual(TicketEvent.objects.count(),0)
    def test_register_hash_and_group(self):
        r=self.client.post('/api/register/',{'username':'newuser','password':'strongpass123'},format='json'); self.assertEqual(r.status_code,201); u=User.objects.get(username='newuser'); self.assertNotEqual(u.password,'strongpass123'); self.assertTrue(u.check_password('strongpass123')); self.assertTrue(u.groups.filter(name='Заявитель').exists())
    def test_jwt_profile(self):
        r=self.client.post('/api/token/',{'username':'a','password':'strongpass123'},format='json'); self.assertEqual(r.status_code,200); self.client.credentials(HTTP_AUTHORIZATION='Bearer '+r.data['access']); self.assertEqual(self.client.get('/api/me/').data['role'],'Заявитель')
    def test_refresh_reuse(self):
        r=self.client.post('/api/token/',{'username':'a','password':'strongpass123'},format='json'); token=r.data['refresh']; fresh=self.client.post('/api/token/refresh/',{'refresh':token},format='json'); self.assertEqual(fresh.status_code,200); self.assertEqual(self.client.post('/api/token/refresh/',{'refresh':token},format='json').status_code,401)

    def test_comment_html_form_has_text_field(self):
        self.auth(self.a)
        response = self.client.get(self.url+'comments/', HTTP_ACCEPT='text/html')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="text"')
        self.assertNotContains(response, 'name="subject"')
