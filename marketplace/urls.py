from django.urls import path
from . import views

urlpatterns = [
    path('', views.item_list, name='item_list'),
    path('ofrezco/', views.offering, name='offering'),
    path('administrador/', views.admin_panel, name='admin_panel'),
    path('administrador/llave/nueva/', views.admin_new_key, name='admin_new_key'),
    path('administrador/llave/<int:pk>/cambiar/', views.admin_change_key, name='admin_change_key'),
    path('me-interesan/', views.interested, name='interested'),
    path('llave/', views.identity_page, name='identity'),
    path('llave/datos/', views.profile, name='profile'),
    path('llave/buscar/', views.key_lookup, name='key_lookup'),
    path('llave/restaurar/', views.key_restore, name='key_restore'),
    path('llave/recrear/', views.key_recreate, name='key_recreate'),
    path('ofrecer/', views.item_create, name='item_create'),
    path('articulo/<int:pk>/', views.item_detail, name='item_detail'),
    path('articulo/<int:pk>/mensaje/', views.send_message, name='send_message'),
    path('articulo/<int:pk>/conversacion/<int:cpk>/leido/', views.mark_read, name='mark_read'),
    path('articulo/<int:pk>/editar/', views.item_edit, name='item_edit'),
    path('articulo/<int:pk>/aprobar/', views.item_approve, name='item_approve'),
    path('articulo/<int:pk>/cancelar/', views.item_cancel, name='item_cancel'),
    path('articulo/<int:pk>/restaurar/', views.item_restore, name='item_restore'),
    path('articulo/<int:pk>/estado/', views.item_set_status, name='item_set_status'),
    path('articulo/<int:pk>/eliminar/', views.item_delete, name='item_delete'),
    path('articulo/<int:pk>/interes/', views.toggle_interest, name='toggle_interest'),
]
