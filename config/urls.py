from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from core import views as v
from core.views_roles import rol_panel
from core.views_student import TalabaParolView, UniBaseLoginView, talaba_kabinet
from core.forms import KirishForm

admin.site.site_header = "UniBase — Administrator"
admin.site.site_title = "UniBase"
admin.site.index_title = "Ma'lumotlar bazasini boshqarish"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("kirish/", UniBaseLoginView.as_view(template_name="registration/login.html", authentication_form=KirishForm), name="login"),
    path("chiqish/", auth_views.LogoutView.as_view(), name="logout"),

    path("", v.dashboard, name="dashboard"),
    path("ish-maydonim/", rol_panel, name="rol_panel"),
    path("kabinet/", talaba_kabinet, name="talaba_kabinet"),
    path("kabinet/parol/", TalabaParolView.as_view(), name="talaba_kabinet_parol"),
    path("yil/", v.yil_tanlash, name="yil_tanlash"),
    path("qidiruv/", v.qidiruv, name="qidiruv"),

    path("talabalar/", v.talabalar, name="talabalar"),
    path("talabalar/excel/", v.talabalar_excel, name="talabalar_excel"),
    path("talabalar/yangi/", v.talaba_form, name="talaba_yangi"),
    path("talabalar/<int:pk>/", v.talaba_detail, name="talaba_detail"),
    path("talabalar/<int:pk>/tahrirlash/", v.talaba_form, name="talaba_edit"),
    path("talabalar/<int:pk>/ochirish/", v.talaba_delete, name="talaba_delete"),

    path("fakultetlar/", v.fakultetlar, name="fakultetlar"),
    path("fakultetlar/yangi/", v.fakultet_form, name="fakultet_yangi"),
    path("fakultetlar/<int:pk>/tahrirlash/", v.fakultet_form, name="fakultet_edit"),
    path("fakultetlar/<int:pk>/ochirish/", v.fakultet_delete, name="fakultet_delete"),

    path("kafedralar/", v.kafedralar, name="kafedralar"),
    path("kafedralar/yangi/", v.kafedra_form, name="kafedra_yangi"),
    path("kafedralar/<int:pk>/tahrirlash/", v.kafedra_form, name="kafedra_edit"),
    path("kafedralar/<int:pk>/ochirish/", v.kafedra_delete, name="kafedra_delete"),

    path("yonalishlar/", v.yonalishlar, name="yonalishlar"),
    path("yonalishlar/yangi/", v.yonalish_form, name="yonalish_yangi"),
    path("yonalishlar/<int:pk>/tahrirlash/", v.yonalish_form, name="yonalish_edit"),
    path("yonalishlar/<int:pk>/ochirish/", v.yonalish_delete, name="yonalish_delete"),

    path("guruhlar/", v.guruhlar, name="guruhlar"),
    path("guruhlar/yangi/", v.guruh_form, name="guruh_yangi"),
    path("guruhlar/<int:pk>/tahrirlash/", v.guruh_form, name="guruh_edit"),
    path("guruhlar/<int:pk>/ochirish/", v.guruh_delete, name="guruh_delete"),

    path("kontingent/", v.kontingent, name="kontingent"),
    path("kontingent/harakatlar/", v.harakatlar, name="harakatlar"),
    path("kontingent/buyruq/", v.harakat_yangi, name="harakat_yangi"),

    path("hisobotlar/", v.hisobotlar, name="hisobotlar"),
    path("hisobotlar/yarat/", v.hisobot_yarat, name="hisobot_yarat"),
    path("hisobotlar/korish/", v.hisobot_korish, name="hisobot_korish"),
    path("hisobotlar/barchasi/", v.hisobotlar_barchasi, name="hisobotlar_barchasi"),
    path("hisobotlar/<int:pk>/yuklash/", v.hisobot_yuklash, name="hisobot_yuklash"),

    path("smart-reports/", v.smart_reports, name="smart_reports"),
    path("smart-reports/reja/", v.reja_qosh, name="reja_qosh"),
    path("smart-reports/reja/<int:pk>/holat/", v.reja_holat, name="reja_holat"),
    path("smart-reports/reja/<int:pk>/ochirish/", v.reja_ochir, name="reja_ochir"),
    path("smart-reports/reja/<int:pk>/bajar/", v.reja_bajar, name="reja_bajar"),
    path("ai/", v.ai_sahifa, name="ai"),
    path("ai/sorov/", v.ai_sorov, name="ai_sorov"),
    path("ai/tozalash/", v.ai_tozalash, name="ai_tozalash"),
    path("ai/<int:pk>/baho/", v.ai_baho, name="ai_baho"),
    path("ai/<int:pk>/hisobot/", v.ai_hisobot, name="ai_hisobot"),

    path("smart-data/", v.smart_data, name="smart_data"),
    path("smart-data/tekshir/", v.sifat_tekshir, name="sifat_tekshir"),
    path("smart-data/tuzat/", v.sifat_tuzat, name="sifat_tuzat"),
    path("smart-data/korib-chiqish/", v.muammolar_korib, name="muammolar_korib"),
    path("smart-data/tarix/", v.sifat_tarixi, name="sifat_tarixi"),
    path("smart-data/muammo/<int:pk>/", v.muammo_holat, name="muammo_holat"),

    path("malumotlar-bazasi/", v.db_visualizer, name="db_visualizer"),
    path("malumotlar-bazasi/sql/", v.sql_bajar, name="sql_bajar"),

    path("xavfsizlik/", v.xavfsizlik, name="xavfsizlik"),
    path("xavfsizlik/sessiyalar/", v.sessiyalarni_tugat, name="sessiyalarni_tugat"),
    path("xavfsizlik/tiklash/", v.zaxira_tiklash, name="zaxira_tiklash"),
    path("xavfsizlik/zaxira/<str:nom>/", v.zaxira_fayl, name="zaxira_fayl"),
    path("ozgarishlar/", v.ozgarishlar, name="ozgarishlar"),

    path("import/", v.smart_import, name="smart_import"),
    path("import/tasdiqlash/", v.import_tasdiqla, name="import_tasdiqla"),
    path("import/shablon/", v.import_shablon, name="import_shablon"),
    path("talabalar/<int:pk>/malumotnoma/", v.malumotnoma, name="malumotnoma"),
    path("talabalar/<int:pk>/rasm/", v.talaba_rasm, name="talaba_rasm"),
    path("talabalar/<int:pk>/hujjat/", v.hujjat_yukla, name="hujjat_yukla"),
    path("talabalar/<int:pk>/qarindosh/", v.qarindosh_qosh, name="qarindosh_qosh"),
    path("talabalar/<int:pk>/izoh/", v.izoh_qosh, name="izoh_qosh"),
    path("talabalar/<int:pk>/qr/", v.talaba_qr, name="talaba_qr"),
    path("hujjat/<int:pk>/", v.hujjat_fayl, name="hujjat_fayl"),
    path("hujjat/<int:pk>/ochirish/", v.hujjat_ochir, name="hujjat_ochir"),
    path("qarindosh/<int:pk>/ochirish/", v.qarindosh_ochir, name="qarindosh_ochir"),
    path("tekshir/<str:token>/", v.talaba_tekshir, name="talaba_tekshir"),

    path("manifest.webmanifest", v.manifest, name="manifest"),
    path("sw.js", v.service_worker, name="service_worker"),

    path("boshqaruv/", v.admin_panel, name="admin_panel"),
    path("boshqaruv/foydalanuvchi/yangi/", v.foydalanuvchi_form, name="foydalanuvchi_yangi"),
    path("boshqaruv/foydalanuvchi/<int:pk>/", v.foydalanuvchi_form, name="foydalanuvchi_edit"),
    path("boshqaruv/foydalanuvchi/<int:pk>/holat/", v.foydalanuvchi_holat, name="foydalanuvchi_holat"),
    path("boshqaruv/foydalanuvchi/<int:pk>/ochirish/", v.foydalanuvchi_delete, name="foydalanuvchi_delete"),
    path("boshqaruv/sozlamalar/", v.sozlamalar_saqlash, name="sozlamalar_saqlash"),
    path("boshqaruv/zaxira/", v.zaxira_yarat, name="zaxira_yarat"),
    path("boshqaruv/zaxira/yuklash/", v.zaxira_yuklash, name="zaxira_yuklash"),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
