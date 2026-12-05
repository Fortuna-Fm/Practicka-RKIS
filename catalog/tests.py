from datetime import timedelta

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import RenewBookForm, RenewBookModelForm
from .models import Author, Book, BookInstance, Genre


class RenewFormTests(TestCase):
    def test_boundaries_and_invalid_dates(self):
        today = timezone.localdate()
        for form_class, field in [(RenewBookForm, 'renewal_date'), (RenewBookModelForm, 'due_back')]:
            for offset, valid in [(-1, False), (0, True), (28, True), (29, False)]:
                with self.subTest(form=form_class.__name__, offset=offset):
                    form = form_class({field: (today + timedelta(days=offset)).isoformat()})
                    self.assertEqual(form.is_valid(), valid, form.errors)
            self.assertFalse(form_class({field: ''}).is_valid())


class FormsViewsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('reader', password='testpass123')
        cls.librarian = User.objects.create_user('librarian', password='testpass123')
        cls.librarian.user_permissions.add(*Permission.objects.filter(
            content_type__app_label='catalog', codename__in=[
                'can_mark_returned', 'add_author', 'change_author', 'delete_author',
                'add_book', 'change_book', 'delete_book',
            ]))
        cls.author = Author.objects.create(first_name='Jane', last_name='Doe')
        cls.genre = Genre.objects.create(name='Fiction')
        cls.book = Book.objects.create(title='Original', author=cls.author, summary='Summary', isbn='1234567890123')
        cls.book.genre.add(cls.genre)
        cls.copy = BookInstance.objects.create(book=cls.book, imprint='Publisher', borrower=cls.user, status='o')

    def test_renew_requires_permission(self):
        url = reverse('renew-book-librarian', args=[self.copy.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url, {'renewal_date': timezone.localdate().isoformat()}).status_code, 403)
        self.copy.refresh_from_db()
        self.assertIsNone(self.copy.due_back)

    def test_renew_get_invalid_valid_and_missing(self):
        self.client.force_login(self.librarian)
        url = reverse('renew-book-librarian', args=[self.copy.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].initial['renewal_date'], timezone.localdate() + timedelta(weeks=3))
        response = self.client.post(url, {'renewal_date': (timezone.localdate() - timedelta(days=1)).isoformat()})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.copy.refresh_from_db()
        self.assertIsNone(self.copy.due_back)
        target = timezone.localdate() + timedelta(days=5)
        self.assertRedirects(self.client.post(url, {'renewal_date': target.isoformat()}), reverse('all-borrowed'))
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.due_back, target)
        self.assertEqual(self.client.get('/catalog/book/00000000-0000-0000-0000-000000000000/renew/').status_code, 404)

    def test_author_crud_and_access(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse('author_create'), {'first_name': 'X', 'last_name': 'Y'}).status_code, 403)
        self.client.force_login(self.librarian)
        response = self.client.post(reverse('author_create'), {'first_name': 'Leo', 'last_name': 'Tolstoy', 'date_of_birth': '1828-09-09', 'date_of_death': ''})
        author = Author.objects.get(last_name='Tolstoy')
        self.assertRedirects(response, author.get_absolute_url())
        response = self.client.post(reverse('author_update', args=[author.pk]), {'first_name': 'Lev', 'last_name': 'Tolstoy', 'date_of_birth': '', 'date_of_death': ''})
        self.assertRedirects(response, author.get_absolute_url())
        author.refresh_from_db()
        self.assertEqual(author.first_name, 'Lev')
        self.assertEqual(self.client.get(reverse('author_delete', args=[author.pk])).status_code, 200)
        self.assertTrue(Author.objects.filter(pk=author.pk).exists())
        self.assertRedirects(self.client.post(reverse('author_delete', args=[author.pk])), reverse('authors'))
        self.assertFalse(Author.objects.filter(pk=author.pk).exists())

    def test_book_crud_and_access(self):
        data = {'title': 'New', 'author': self.author.pk, 'summary': 'A story', 'isbn': '1234567890123', 'genre': [self.genre.pk]}
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse('book_create'), data).status_code, 403)
        self.client.force_login(self.librarian)
        response = self.client.post(reverse('book_create'), data)
        book = Book.objects.get(title='New')
        self.assertRedirects(response, book.get_absolute_url())
        data['title'] = 'Updated'
        self.assertRedirects(self.client.post(reverse('book_update', args=[book.pk]), data), book.get_absolute_url())
        book.refresh_from_db()
        self.assertEqual(book.title, 'Updated')
        self.assertEqual(self.client.get(reverse('book_delete', args=[book.pk])).status_code, 200)
        self.assertTrue(Book.objects.filter(pk=book.pk).exists())
        self.assertRedirects(self.client.post(reverse('book_delete', args=[book.pk])), reverse('books'))
        self.assertFalse(Book.objects.filter(pk=book.pk).exists())

    def test_pages_and_deleted_book_copy(self):
        self.client.force_login(self.librarian)
        for name in ['index', 'books', 'authors', 'all-borrowed', 'my-borrowed', 'book_create', 'author_create']:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.book.delete()
        self.copy.refresh_from_db()
        self.assertIn('Deleted book', str(self.copy))
        self.assertEqual(self.client.get(reverse('all-borrowed')).status_code, 200)
