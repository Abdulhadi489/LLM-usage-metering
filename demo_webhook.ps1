$envLine = Get-Content .env | Select-String "STRIPE_WEBHOOK_SECRET="
$webhookSecret = ($envLine -split "=", 2)[1].Trim()

if (-not $webhookSecret -or $webhookSecret -eq "whsec_placeholder") {
    Write-Host "STRIPE_WEBHOOK_SECRET not set in .env" -ForegroundColor Red
    exit 1
}

function Sign-StripePayload($payload, $secret) {
    $timestamp = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $signedPayload = "$timestamp.$payload"
    $hmac = New-Object System.Security.Cryptography.HMACSHA256
    $hmac.Key = [Text.Encoding]::UTF8.GetBytes($secret)
    $hashBytes = $hmac.ComputeHash([Text.Encoding]::UTF8.GetBytes($signedPayload))
    $hex = -join ($hashBytes | ForEach-Object { $_.ToString("x2") })
    return "t=$timestamp,v1=$hex"
}

if (-not $demo2) {
    Write-Host "No demo2 tenant found - creating a fresh one." -ForegroundColor Yellow
    $demo2 = Invoke-RestMethod -Uri http://localhost:8000/tenants -Method Post -ContentType "application/json" -Body '{"name":"Webhook Demo Tenant"}'
}

Write-Host "`n================ PART 1: FORGED SIGNATURE ================" -ForegroundColor Cyan
$forgedPayload = '{"id":"evt_demo_forged","type":"checkout.session.completed","data":{"object":{"client_reference_id":"fake-tenant-id","customer":"cus_demo_forged","subscription":"sub_demo_forged"}}}'
$badSig = Sign-StripePayload -payload $forgedPayload -secret "whsec_totally_wrong_secret_on_purpose"

Write-Host "Sending a webhook signed with the WRONG secret..."
try {
    Invoke-RestMethod -Uri http://localhost:8000/webhooks/stripe -Method Post -Body $forgedPayload -ContentType "application/json" -Headers @{ "stripe-signature" = $badSig }
    Write-Host "UNEXPECTED: this should have been rejected!" -ForegroundColor Red
} catch {
    Write-Host "REJECTED, as expected." -ForegroundColor Green
    Write-Host "  Status code:" $_.Exception.Response.StatusCode.value__
    Write-Host "  Body:" $_.ErrorDetails.Message
}

Write-Host "`n================ PART 2: REAL EVENT, SENT ONCE ================" -ForegroundColor Cyan
$randomEventId = "evt_demo_replay_" + (Get-Random)
$replayPayload = '{"id":"' + $randomEventId + '","type":"checkout.session.completed","data":{"object":{"client_reference_id":"' + $demo2.id + '","customer":"cus_demo_replay","subscription":"sub_demo_replay"}}}'
$goodSig = Sign-StripePayload -payload $replayPayload -secret $webhookSecret

Write-Host "Sending a correctly-signed webhook for the first time (event id: $randomEventId)..."
$firstSend = Invoke-RestMethod -Uri http://localhost:8000/webhooks/stripe -Method Post -Body $replayPayload -ContentType "application/json" -Headers @{ "stripe-signature" = $goodSig }
$firstSend | Format-List

Write-Host "`n================ PART 3: SAME EVENT, SENT AGAIN ================" -ForegroundColor Cyan
Write-Host "Sending the EXACT SAME event a second time..."
$secondSend = Invoke-RestMethod -Uri http://localhost:8000/webhooks/stripe -Method Post -Body $replayPayload -ContentType "application/json" -Headers @{ "stripe-signature" = $goodSig }
$secondSend | Format-List

Write-Host "`n================ SUMMARY ================" -ForegroundColor Cyan
Write-Host "Forged signature  -> rejected (400), nothing changed"
Write-Host "First real event  -> status: $($firstSend.status)"
Write-Host "Replayed event    -> status: $($secondSend.status)   <- should say ignored_duplicate"
