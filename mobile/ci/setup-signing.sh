#!/usr/bin/env bash
# Interactive first setup for an authorized repository writer. Never run in CI or with debug tracing.
set +x
set -euo pipefail
umask 077
unset GH_DEBUG JAVA_TOOL_OPTIONS JDK_JAVA_OPTIONS _JAVA_OPTIONS
export GH_HOST=github.com GH_PROMPT_DISABLED=1 GH_PAGER=cat
repo=gmsreza530-tech/FitCoach-AI
fail() { printf '%s\n' "$1" >&2; exit 1; }
[[ ${CODESPACES:-} == true && -z ${CI:-} && -t 0 && -t 1 ]] ||
    fail 'فقط در ترمینال خصوصی Codespaces اجرا کن.'
[[ $(git branch --show-current) == app-dev && ${GITHUB_REPOSITORY:-} == "$repo" ]] ||
    fail 'مخزن FitCoach-AI و شاخهٔ app-dev را انتخاب کن.'
for tool in keytool gh base64 sha256sum; do
    command -v "$tool" >/dev/null || fail "ابزار در دسترس نیست: $tool"
done
# Repository secrets on personal repos support collaborators. Codespaces
# may still lack Secrets scope, so inspect() separately selects manual setup.
login=$(gh api user --jq .login 2>/dev/null) || fail 'ورود به GitHub تأیید نشد. حساب Codespaces را بررسی کن.'
[[ "$login" =~ ^[a-zA-Z0-9-]+$ ]] || fail 'شناسهٔ GitHub تأیید نشد.'
if [[ "${login,,}" != "${repo%/*}" ]]; then
    access=$(gh api "repos/$repo/collaborators/$login/permission" --jq .permission 2>/dev/null) || access=''
    case "$access" in
        admin|maintain|write) ;;
        ''|null)
            push=$(gh api "repos/$repo" --jq .permissions.push 2>/dev/null) || push=''
            [[ "$push" == true ]] || fail 'دسترسی نوشتن در مخزن تأیید نشد.'
            ;;
        *) fail 'حساب جاری دسترسی نوشتن در مخزن ندارد.' ;;
    esac
fi
dir="$HOME/FitCoach-Private"
[[ ! -L "$dir" ]] || fail 'مسیر پشتیبان نامعتبر است.'
mkdir -p "$dir"
[[ -O "$dir" ]] || fail 'مالک پوشه را بررسی کن.'
chmod 700 "$dir"
if git -C "$dir" rev-parse --show-toplevel >/dev/null 2>&1; then
    fail 'پوشهٔ خصوصی نباید در مخزن باشد.'
fi
backup="$dir/preview.p12.b64"
cert="$dir/certificate.txt"
[[ ! -L "$backup" && ! -L "$cert" ]] || fail 'فایل پشتیبان نامعتبر است.'
inspect() {
    local secrets variables
    secrets=$(gh api --paginate "repos/$repo/actions/secrets?per_page=100" --jq '.secrets[].name' 2>/dev/null) || return 1
    variables=$(gh api --paginate "repos/$repo/actions/variables?per_page=100" --jq '.variables[].name' 2>/dev/null) || return 1
    if grep -Eiq '^FITCOACH_(KEYSTORE_B64|STORE_PASSWORD|CERT_SHA256)$' <<<"$secrets"$'\n'"$variables"; then
        fail 'تنظیمات قبلی پیدا شد. برای جلوگیری از جایگزینی کلید، کار متوقف شد.'
    fi
}
auto=yes
if ! inspect; then
    auto=no
    echo 'دسترسی خودکار به تنظیمات نیست. نصب دستی از مرورگر لازم است.'
fi
echo 'فقط برای اولین امضا. ابتدا در تنظیمات مخزن نبود دو Secret و متغیر گواهی را بررسی کن.'
read -r -p 'اگر کلید قبلی نداری و هیچ‌یک از سه مقدار ثبت نشده، YES بنویس: ' ok
[[ "$ok" == YES ]] || fail 'متوقف شد.'
tmp=$(mktemp -d)
trap 'unset pass again; rm -f "$tmp/key.p12" "$tmp/check.p12"; rmdir "$tmp"' EXIT
unset pass again
read -r -s -p 'رمز جدید و یکتا یا رمز همان پشتیبان (حداقل ۲۰ نویسهٔ انگلیسی بدون فاصله): ' pass
echo
LC_ALL=C
[[ $pass =~ ^[[:graph:]]{20,128}$ ]] || fail 'از ۲۰ تا ۱۲۸ نویسهٔ انگلیسی، علامت یا عدد بدون فاصله استفاده کن.'
read -r -s -p 'رمز را تکرار کن: ' again
echo
[[ "$pass" == "$again" ]] || fail 'رمزها یکسان نیستند.'
unset again
if [[ ! -e "$backup" ]]; then
    [[ ! -e "$cert" ]] || fail 'گواهی قبلی پیدا شد. پشتیبان همان گواهی را بازیابی کن.'
    P12_PASS="$pass" keytool -genkeypair -storetype PKCS12 -keystore "$tmp/key.p12" \
      -storepass:env P12_PASS -alias preview -keyalg RSA -keysize 3072 -validity 10000 \
      -dname 'CN=FitCoach Android Preview' >/dev/null 2>&1 || fail 'ساخت کلید موفق نبود.'
    (set -C; base64 -w0 "$tmp/key.p12" > "$backup")
fi
base64 -d "$backup" > "$tmp/check.p12"
if [[ -f "$tmp/key.p12" ]]; then cmp -s "$tmp/key.p12" "$tmp/check.p12"; fi
fingerprint=$(P12_PASS="$pass" keytool -exportcert -storetype PKCS12 -keystore "$tmp/check.p12" \
    -storepass:env P12_PASS -alias preview 2>/dev/null | sha256sum | cut -d' ' -f1) ||
    fail 'پشتیبان یا رمز آن معتبر نیست. کلید تازه نساز.'
if [[ -e "$cert" ]]; then
    [[ $(cat "$cert") == "$fingerprint" ]] || fail 'گواهی با پشتیبان سازگار نیست.'
else
    (set -C; printf '%s\n' "$fingerprint" > "$cert")
fi
echo "پوشهٔ خصوصی: $dir"
echo 'از منوی File و Add Folder to Workspace پوشهٔ بالا را باز کن. هر دو فایل را Download کن.'
echo 'پشتیبان رمزدار را خصوصی نگه دار. رمز را جداگانه حفظ کن. هیچ‌کدام را در چت نفرست.'
if [[ "$auto" != yes ]]; then
    echo 'پشتیبان آماده شد. طبق بخش «ثبت دستی» راهنما پیش برو. هنوز چیزی در GitHub ثبت نشده است.'
    exit 0
fi
read -r -p 'پس از ذخیرهٔ هر دو فایل و رمز، برای ثبت در GitHub بنویس SAVE: ' ok
[[ "$ok" == SAVE ]] || fail 'چیزی در GitHub ثبت نشد.'
inspect || fail 'دسترسی به تنظیمات ممکن نیست. از راهنمای ثبت دستی استفاده کن.'
gh secret set FITCOACH_KEYSTORE_B64 --repo "$repo" < "$backup" >/dev/null 2>&1 ||
    fail 'ثبت خودکار فایل انجام نشد. بخش ثبت دستی را بخوان.'
printf '%s' "$pass" | gh secret set FITCOACH_STORE_PASSWORD --repo "$repo" >/dev/null 2>&1 ||
    fail 'ثبت رمز انجام نشد. با همین پشتیبان فقط تنظیمات باقیمانده را ثبت کن.'
unset pass
gh variable set FITCOACH_CERT_SHA256 --repo "$repo" --body "$fingerprint" >/dev/null 2>&1 ||
    fail 'ثبت اثر انگشت انجام نشد. فقط متغیر گواهی را دستی ثبت کن.'
echo 'سه تنظیم امضا ثبت شد. Codespace را متوقف کن و در چت فقط بگو «ثبت شد».'
