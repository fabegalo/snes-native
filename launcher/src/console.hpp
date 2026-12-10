#pragma once
// What differs between consoles: content, firmware roles and how the project's
// CLI is invoked. Everything else in the launcher is console-neutral.
#include "entry.hpp"

#include <QJsonObject>
#include <QStringList>
#include <QVariantList>
#include <QVariantMap>
#include <QVector>

namespace nl::console {
QVariantMap brand();
QStringList scan_suffixes();   // lower case, without the dot
QStringList default_folders(); // relative to the project root, scanned when present
QStringList build_tools();     // executables preparation needs on PATH
QStringList file_filters();    // file dialog filters (English; the UI translates them)

// Firmware the user selected for a role, or the first ready one.
const Entry* active_firmware(const QVector<Entry>& entries, const QVariantMap& active, const QString& role);
QVariantList firmware_slots(const QVector<Entry>& entries, const QVariantMap& active, const QString& root);

// Secondary media an adapter profile (Entry::role of a game) accepts, as scripts/snes.py
// options: [{role, title, required}]. Plain cartridges have none.
QVariantList media_roles(const QString& profile);

struct Command {
    QStringList arguments; // after the Python interpreter
    QString error;         // why the entry cannot be prepared or started (English)
};
// mode: "prepare" or "play".
Command command(const Entry& entry, const QString& mode, const QVector<Entry>& entries, const QVariantMap& active,
                const QJsonObject& settings, const QString& root);
// Progress label for one line of CLI output, or empty to keep the current one.
QString stage(const QString& line, const QString& mode);
QString initial_stage(const QString& mode);
// Native sessions need a host adapter: Win32 on Windows, SDL 3 on Linux and macOS.
bool host_supported();
} // namespace nl::console
