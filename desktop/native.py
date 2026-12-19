"""Ovanllama's window. WPF, not a browser and not a stock WinForms form."""

from __future__ import annotations

import json
import os
import subprocess
import threading

import clr

_WPF = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
clr.AddReference(_WPF + r"\WindowsBase.dll")
clr.AddReference(_WPF + r"\PresentationCore.dll")
clr.AddReference(_WPF + r"\PresentationFramework.dll")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Xaml")

import httpx
from System import Action, TimeSpan
from System.Windows import Visibility, Window, WindowStartupLocation, WindowState
from System.Windows.Input import ModifierKeys
from System.Windows.Controls import TreeViewItem
from System.Windows.Documents import FlowDocument, Paragraph, Run, TextRange
from System.Windows.Media import BrushConverter
from System.Windows.Forms import DialogResult, FolderBrowserDialog
from System.Windows.Input import Key
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Markup import XamlReader
from System.Windows.Threading import DispatcherTimer
from System.Threading import ApartmentState, Thread, ThreadStart

from pathlib import Path

from desktop.colors import find_error, format_code, language_for, tokens
from ovanllama.bots import find_bot, list_bots, save_bot, save_routine as save_bot_routine
from ovanllama.complete import FIM_MODELS, complete, explain, installed_fim_model
from ovanllama.diffs import apply_change, instruction, parse_reply, preview, review_rows
from ovanllama.envfile import env_value, ollama_base_url
from ovanllama.installer import ensure_ollama, ollama_executable
from ovanllama.mcpconfig import project_servers
from ovanllama.projects import list_projects, remember_project
from ovanllama.routines import list_routines, save_routine
from ovanllama.shell import run_command
from ovanllama.workspace import current_root, list_dir, project_context, read_file, set_root, write_file

XAML = """
<Grid xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
      xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
      Background="#141414" TextElement.Foreground="#E8E8E8" UseLayoutRounding="True">
  <Grid.Resources>
    <SolidColorBrush x:Key="{x:Static SystemColors.MenuBrushKey}" Color="#1E1E1E"/>
    <SolidColorBrush x:Key="{x:Static SystemColors.MenuBarBrushKey}" Color="#141414"/>
    <SolidColorBrush x:Key="{x:Static SystemColors.MenuTextBrushKey}" Color="#E8E8E8"/>
    <SolidColorBrush x:Key="{x:Static SystemColors.HighlightBrushKey}" Color="#2A2D2E"/>
    <SolidColorBrush x:Key="{x:Static SystemColors.HighlightTextBrushKey}" Color="#FFFFFF"/>
    <SolidColorBrush x:Key="{x:Static SystemColors.ControlBrushKey}" Color="#1E1E1E"/>
    <SolidColorBrush x:Key="{x:Static SystemColors.ControlTextBrushKey}" Color="#E8E8E8"/>
    <Style TargetType="MenuItem">
      <Setter Property="Foreground" Value="#E8E8E8"/>
      <Setter Property="Background" Value="#1E1E1E"/>
    </Style>
    <Style TargetType="Button">
      <Setter Property="Foreground" Value="#F2F2F2"/>
      <Setter Property="Background" Value="#2A2A2A"/>
      <Setter Property="FontSize" Value="13"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="Bd" Background="{TemplateBinding Background}" CornerRadius="8" Padding="12,7">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Bd" Property="Background" Value="#3A3A3A"/>
              </Trigger>
              <Trigger Property="IsPressed" Value="True">
                <Setter TargetName="Bd" Property="Opacity" Value="0.8"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="TextBox">
      <Setter Property="Foreground" Value="#E8E8E8"/>
      <Setter Property="CaretBrush" Value="#FFFFFF"/>
      <Setter Property="SelectionBrush" Value="#3D5A80"/>
      <Setter Property="Background" Value="Transparent"/>
      <Setter Property="BorderThickness" Value="0"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="TextBox">
            <ScrollViewer x:Name="PART_ContentHost" Background="{TemplateBinding Background}" Focusable="False"/>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="RichTextBox">
      <Setter Property="Foreground" Value="#E6E6E6"/>
      <Setter Property="CaretBrush" Value="#FFFFFF"/>
      <Setter Property="SelectionBrush" Value="#3D5A80"/>
      <Setter Property="Background" Value="#161616"/>
      <Setter Property="BorderThickness" Value="0"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="RichTextBox">
            <Border Background="{TemplateBinding Background}" Padding="{TemplateBinding Padding}">
              <ScrollViewer x:Name="PART_ContentHost" Focusable="False"/>
            </Border>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="ListBox">
      <Setter Property="Background" Value="#181818"/>
      <Setter Property="Foreground" Value="#E6E6E6"/>
      <Setter Property="BorderThickness" Value="0"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ListBox">
            <Border Background="{TemplateBinding Background}">
              <ScrollViewer>
                <ItemsPresenter/>
              </ScrollViewer>
            </Border>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="ListBoxItem">
      <Setter Property="Foreground" Value="#E6E6E6"/>
      <Setter Property="Padding" Value="8,6"/>
      <Setter Property="Background" Value="Transparent"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ListBoxItem">
            <Border x:Name="Row" Background="{TemplateBinding Background}" Padding="{TemplateBinding Padding}" CornerRadius="6">
              <ContentPresenter/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsSelected" Value="True">
                <Setter TargetName="Row" Property="Background" Value="#2A2D2E"/>
              </Trigger>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Row" Property="Background" Value="#232323"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="ComboBox">
      <Setter Property="Foreground" Value="#FFFFFF"/>
      <Setter Property="Background" Value="#2A2A2A"/>
      <Setter Property="BorderBrush" Value="#3C3C3C"/>
      <Setter Property="Padding" Value="8,4"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ComboBox">
            <Grid>
              <ToggleButton Focusable="False" ClickMode="Press"
                            IsChecked="{Binding IsDropDownOpen, Mode=TwoWay, RelativeSource={RelativeSource TemplatedParent}}">
                <ToggleButton.Template>
                  <ControlTemplate TargetType="ToggleButton">
                    <Border Background="#2A2A2A" BorderBrush="#3C3C3C" BorderThickness="1" CornerRadius="6" Padding="8,5">
                      <TextBlock Text="▾" HorizontalAlignment="Right" Foreground="#CCCCCC"/>
                    </Border>
                  </ControlTemplate>
                </ToggleButton.Template>
              </ToggleButton>
              <ContentPresenter Margin="10,4,24,4" Content="{TemplateBinding SelectionBoxItem}"
                                ContentTemplate="{TemplateBinding SelectionBoxItemTemplate}"
                                VerticalAlignment="Center" IsHitTestVisible="False"/>
              <Popup IsOpen="{TemplateBinding IsDropDownOpen}" Placement="Bottom" AllowsTransparency="True">
                <Border Background="#2A2A2A" BorderBrush="#3C3C3C" BorderThickness="1" MinWidth="{TemplateBinding ActualWidth}">
                  <ScrollViewer MaxHeight="220">
                    <ItemsPresenter/>
                  </ScrollViewer>
                </Border>
              </Popup>
            </Grid>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="ComboBoxItem">
      <Setter Property="Foreground" Value="#F2F2F2"/>
      <Setter Property="Background" Value="#2A2A2A"/>
      <Setter Property="Padding" Value="8,5"/>
    </Style>
    <Style TargetType="TreeViewItem">
      <Setter Property="Foreground" Value="#E6E6E6"/>
      <Setter Property="FontSize" Value="13"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="TreeViewItem">
            <StackPanel>
              <Border x:Name="Row" Background="Transparent" CornerRadius="6" Padding="8,5" Margin="2,1">
                <DockPanel>
                  <ToggleButton x:Name="Expand" DockPanel.Dock="Left" Width="14" Margin="0,0,6,0"
                                Focusable="False" IsChecked="{Binding IsExpanded, RelativeSource={RelativeSource TemplatedParent}}">
                    <ToggleButton.Template>
                      <ControlTemplate TargetType="ToggleButton">
                        <TextBlock x:Name="Mark" Text="›" Foreground="#8A8A8A" FontSize="14" VerticalAlignment="Center"/>
                        <ControlTemplate.Triggers>
                          <Trigger Property="IsChecked" Value="True">
                            <Setter TargetName="Mark" Property="Text" Value="⌄"/>
                          </Trigger>
                        </ControlTemplate.Triggers>
                      </ControlTemplate>
                    </ToggleButton.Template>
                  </ToggleButton>
                  <ContentPresenter ContentSource="Header" VerticalAlignment="Center"/>
                </DockPanel>
              </Border>
              <ItemsPresenter x:Name="Children" Margin="18,0,0,0"/>
            </StackPanel>
            <ControlTemplate.Triggers>
              <Trigger Property="IsExpanded" Value="False">
                <Setter TargetName="Children" Property="Visibility" Value="Collapsed"/>
              </Trigger>
              <Trigger Property="HasItems" Value="False">
                <Setter TargetName="Expand" Property="Visibility" Value="Hidden"/>
              </Trigger>
              <Trigger Property="IsSelected" Value="True">
                <Setter TargetName="Row" Property="Background" Value="#2A2D2E"/>
              </Trigger>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Row" Property="Background" Value="#232323"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
  </Grid.Resources>
  <Grid.RowDefinitions>
    <RowDefinition Height="Auto"/>
    <RowDefinition Height="*"/>
    <RowDefinition Height="28"/>
  </Grid.RowDefinitions>
  <DockPanel Grid.Row="0">
  <Menu DockPanel.Dock="Top" Background="#141414" Foreground="#E8E8E8" Padding="10,6">
    <MenuItem Header="File" Foreground="#E8E8E8">
      <MenuItem x:Name="OpenFolder" Header="Open Folder..." Foreground="#E8E8E8" Background="#1E1E1E"/>
      <MenuItem x:Name="SaveFile" Header="Save" Foreground="#E8E8E8" Background="#1E1E1E"/>
      <MenuItem x:Name="FormatFile" Header="Format" Foreground="#E8E8E8" Background="#1E1E1E"/>
      <Separator/>
      <MenuItem x:Name="ExitApp" Header="Exit" Foreground="#E8E8E8" Background="#1E1E1E"/>
    </MenuItem>
    <MenuItem Header="View" Foreground="#E8E8E8">
      <MenuItem x:Name="SimpleMode" Header="Simple" Foreground="#E8E8E8" Background="#1E1E1E"/>
      <MenuItem x:Name="ProMode" Header="Pro" Foreground="#E8E8E8" Background="#1E1E1E"/>
      <Separator/>
      <MenuItem x:Name="ShowTerminal" Header="Terminal" Foreground="#E8E8E8" Background="#1E1E1E"/>
      <MenuItem x:Name="ShowChanges" Header="Changes" Foreground="#E8E8E8" Background="#1E1E1E"/>
    </MenuItem>
    <MenuItem Header="Help" Foreground="#E8E8E8">
      <MenuItem x:Name="AboutApp" Header="About Ovanllama" Foreground="#E8E8E8" Background="#1E1E1E"/>
    </MenuItem>
  </Menu>
  <Border x:Name="SetupBar" DockPanel.Dock="Top" Background="#1B2836" Padding="12,8" Visibility="Collapsed">
    <DockPanel>
      <StackPanel DockPanel.Dock="Right" Orientation="Horizontal">
        <Button x:Name="SetupAll" Content="Set up local AI" Margin="0,0,8,0" Padding="10,4" Background="#0E639C"/>
        <Button x:Name="SetupOllama" Content="Start Ollama" Margin="0,0,8,0" Padding="10,4"/>
        <Button x:Name="SetupChat" Content="Get a chat model" Margin="0,0,8,0" Padding="10,4"/>
        <Button x:Name="SetupFim" Content="Get autocomplete" Padding="10,4"/>
      </StackPanel>
      <TextBlock x:Name="SetupText" Foreground="#E8E8E8" VerticalAlignment="Center" TextWrapping="Wrap"
                 Text="Ovanllama needs a local model before it can answer."/>
    </DockPanel>
  </Border>
  </DockPanel>
  <Grid Grid.Row="1">
    <Grid.ColumnDefinitions>
      <ColumnDefinition Width="280"/>
      <ColumnDefinition Width="*"/>
      <ColumnDefinition Width="380"/>
    </Grid.ColumnDefinitions>
    <Border Grid.Column="0" Background="#181818" BorderBrush="#2B2B2B" BorderThickness="0,0,1,0" Padding="8,8,8,8">
      <DockPanel>
        <StackPanel DockPanel.Dock="Top" Orientation="Horizontal" Margin="4,2,4,8">
          <Button x:Name="TabFiles" Content="Files" Margin="0,0,6,0" Padding="10,4"/>
          <Button x:Name="TabProjects" Content="Projects" Margin="0,0,6,0" Padding="10,4"/>
          <Button x:Name="TabBots" Content="Bots" Padding="10,4"/>
        </StackPanel>
        <Grid>
          <DockPanel x:Name="FilesPane">
            <TextBlock DockPanel.Dock="Top" Text="FILES" Foreground="#BBBBBB" FontSize="11" FontWeight="SemiBold" Margin="8,4,8,10"/>
            <TreeView x:Name="Files" Background="#181818" BorderThickness="0" Foreground="#CCCCCC"/>
          </DockPanel>
          <DockPanel x:Name="ProjectsPane" Visibility="Collapsed">
            <TextBlock DockPanel.Dock="Top" Text="PROJECTS" Foreground="#BBBBBB" FontSize="11" FontWeight="SemiBold" Margin="8,4,8,8"/>
            <TextBlock x:Name="McpList" DockPanel.Dock="Bottom" Foreground="#BBBBBB" FontSize="12" TextWrapping="Wrap" Margin="8,8,8,4"
                       Text="MCP servers for this folder appear here."/>
            <ListBox x:Name="ProjectList"/>
          </DockPanel>
          <DockPanel x:Name="BotsPane" Visibility="Collapsed">
            <StackPanel DockPanel.Dock="Top" Orientation="Horizontal" Margin="4,0,4,8">
              <Button x:Name="NewBot" Content="New bot" Margin="0,0,6,0" Padding="10,4"/>
              <Button x:Name="NewRoutine" Content="New routine" Padding="10,4"/>
            </StackPanel>
          <TextBlock DockPanel.Dock="Top" Text="BOTS" Foreground="#BBBBBB" FontSize="11" FontWeight="SemiBold" Margin="8,0,8,6"/>
          <TextBlock x:Name="BotHint" DockPanel.Dock="Top" Text="No bots yet. New bot stays on this PC, not inside one folder."
                     Foreground="#9A9A9A" FontSize="12" TextWrapping="Wrap" Margin="8,0,8,6"/>
          <ListBox x:Name="BotList" Height="140"/>
          <TextBlock DockPanel.Dock="Top" Text="ROUTINES" Foreground="#BBBBBB" FontSize="11" FontWeight="SemiBold" Margin="8,10,8,6"/>
          <TextBlock x:Name="RoutineHint" DockPanel.Dock="Top" Text="A routine is a saved job. Pick a bot to keep it with that bot, or save it on this folder."
                     Foreground="#9A9A9A" FontSize="12" TextWrapping="Wrap" Margin="8,0,8,6"/>
          <ListBox x:Name="RoutineList"/>
          </DockPanel>
        </Grid>
      </DockPanel>
    </Border>
    <Border Grid.Column="1" Background="#1E1E1E" Padding="0,8,0,0">
      <DockPanel>
        <TextBlock x:Name="FileTitle" DockPanel.Dock="Top" Text="No file open" Foreground="#CCCCCC" FontSize="13" Margin="16,6,16,4"/>
        <DockPanel x:Name="SuggestBar" DockPanel.Dock="Top" Margin="16,0,16,8" Visibility="Collapsed" LastChildFill="True">
          <Button x:Name="AcceptSuggest" DockPanel.Dock="Right" Content="Tab" Margin="8,0,0,0" Padding="10,4"/>
          <TextBlock x:Name="SuggestText" Foreground="#D7BA7D" FontSize="13" VerticalAlignment="Center" TextWrapping="Wrap"/>
        </DockPanel>
        <DockPanel x:Name="FindBar" DockPanel.Dock="Top" Margin="16,0,16,8" Visibility="Collapsed" LastChildFill="True">
          <Button x:Name="FindNext" DockPanel.Dock="Right" Content="Find" Margin="8,0,0,0"/>
          <TextBox x:Name="FindBox" Background="#2A2A2A" Foreground="#FFFFFF" Padding="8,4"/>
        </DockPanel>
        <TextBlock x:Name="Welcome" DockPanel.Dock="Top" Margin="16,12,16,8" FontSize="15" Foreground="#E6E6E6" TextWrapping="Wrap"
                   Text="Start here.&#10;&#10;1. Open a folder from File.&#10;2. Click a file. The colors name what each word is.&#10;3. Press Explain this file. The agent teaches it before any code."/>
        <TextBlock DockPanel.Dock="Top" Margin="16,0,16,8" FontSize="12" TextWrapping="Wrap">
          <Run Text="Blue" Foreground="#569CD6"/>
          <Run Text=" actions   " Foreground="#BBBBBB"/>
          <Run Text="Orange" Foreground="#CE9178"/>
          <Run Text=" quoted text   " Foreground="#BBBBBB"/>
          <Run Text="Green" Foreground="#6A9955"/>
          <Run Text=" notes   " Foreground="#BBBBBB"/>
          <Run Text="Pale" Foreground="#B5CEA8"/>
          <Run Text=" numbers" Foreground="#BBBBBB"/>
        </TextBlock>
        <Border DockPanel.Dock="Bottom" Background="#181818" BorderBrush="#2B2B2B" BorderThickness="0,1,0,0" Height="240">
          <DockPanel>
            <StackPanel DockPanel.Dock="Top" Orientation="Horizontal" Margin="10,8,10,6">
              <Button x:Name="PaneChanges" Content="Changes" Margin="0,0,6,0" Padding="10,4"/>
              <Button x:Name="PaneTerminal" Content="Terminal" Padding="10,4"/>
            </StackPanel>
            <Grid Margin="10,0,10,10">
            <DockPanel x:Name="ChangesPane" Visibility="Collapsed">
              <StackPanel DockPanel.Dock="Top" Orientation="Horizontal" Margin="0,0,0,8">
                <Button x:Name="AcceptChange" Content="Accept" Margin="0,0,6,0" Background="#0E639C"/>
                <Button x:Name="RejectChange" Content="Reject" Margin="0,0,6,0"/>
                <Button x:Name="AcceptAll" Content="Accept all" Margin="0,0,6,0"/>
                <Button x:Name="RejectAll" Content="Reject all"/>
              </StackPanel>
              <TextBlock x:Name="ChangeHint" DockPanel.Dock="Top" Text="No proposed changes. Ask Fix to change a file, then accept or reject it here."
                         Foreground="#BBBBBB" FontSize="12" TextWrapping="Wrap" Margin="0,0,0,8"/>
              <ListBox x:Name="ChangeList" Height="52" Margin="0,0,0,8"/>
              <Grid>
                <Grid.ColumnDefinitions>
                  <ColumnDefinition Width="*"/>
                  <ColumnDefinition Width="8"/>
                  <ColumnDefinition Width="*"/>
                </Grid.ColumnDefinitions>
                <DockPanel Grid.Column="0">
                  <TextBlock DockPanel.Dock="Top" Text="NOW" Foreground="#BBBBBB" FontSize="11" Margin="0,0,0,4"/>
                  <TextBox x:Name="DiffOld" IsReadOnly="True" Background="#1A1A1A" Foreground="#F0A0A0"
                           FontFamily="Cascadia Mono, Consolas" FontSize="12" TextWrapping="Wrap"
                           VerticalScrollBarVisibility="Auto" Padding="8"/>
                </DockPanel>
                <DockPanel Grid.Column="2">
                  <TextBlock DockPanel.Dock="Top" Text="PROPOSED" Foreground="#BBBBBB" FontSize="11" Margin="0,0,0,4"/>
                  <TextBox x:Name="DiffNew" IsReadOnly="True" Background="#1A1A1A" Foreground="#9CDC9C"
                           FontFamily="Cascadia Mono, Consolas" FontSize="12" TextWrapping="Wrap"
                           VerticalScrollBarVisibility="Auto" Padding="8"/>
                </DockPanel>
              </Grid>
            </DockPanel>
            <DockPanel x:Name="TerminalPane">
              <DockPanel DockPanel.Dock="Bottom" Margin="0,8,0,0">
                <Button x:Name="RunCommand" DockPanel.Dock="Right" Content="Run" Width="72" Margin="8,0,0,0" Background="#0E639C"/>
                <Button x:Name="RunProposed" DockPanel.Dock="Right" Content="Run proposed" Margin="8,0,0,0" Visibility="Collapsed"/>
                <Border Background="#2A2A2A" CornerRadius="6" Padding="4,2" BorderBrush="#3C3C3C" BorderThickness="1">
                  <TextBox x:Name="TermInput" Background="#2A2A2A" Foreground="#FFFFFF" Padding="8,6" MinHeight="28"
                           FontFamily="Cascadia Mono, Consolas" FontSize="13"/>
                </Border>
              </DockPanel>
              <TextBox x:Name="TermOut" IsReadOnly="True" Background="#111111" Foreground="#D4D4D4"
                       FontFamily="Cascadia Mono, Consolas" FontSize="12" TextWrapping="Wrap"
                       VerticalScrollBarVisibility="Auto" Padding="8"
                       Text="Commands run in the open folder. Fix can read this output."/>
            </DockPanel>
            </Grid>
          </DockPanel>
        </Border>
        <RichTextBox x:Name="Editor" Background="#1E1E1E" Foreground="#D4D4D4" BorderThickness="0"
                     FontFamily="Cascadia Mono, Consolas" FontSize="14" AcceptsTab="True"
                     VerticalScrollBarVisibility="Auto" HorizontalScrollBarVisibility="Auto" Padding="16,4,16,12"/>
      </DockPanel>
    </Border>
    <Border Grid.Column="2" Background="#181818" BorderBrush="#2B2B2B" BorderThickness="1,0,0,0" Padding="12,8,12,12">
      <DockPanel>
        <TextBlock DockPanel.Dock="Top" Text="AGENT" Foreground="#BBBBBB" FontSize="11" FontWeight="SemiBold" Margin="4,4,4,8"/>
        <StackPanel DockPanel.Dock="Top" Orientation="Horizontal" Margin="4,0,0,10">
          <Button x:Name="Explain" Content="Explain this file" Margin="0,0,8,0" Padding="10,4" Background="#2D2D30"/>
          <Button x:Name="FixFile" Content="Fix" Padding="10,4" Background="#2D2D30"/>
        </StackPanel>
        <Border DockPanel.Dock="Bottom" Background="#252526" CornerRadius="8" Padding="10" Margin="0,12,0,0" BorderBrush="#3C3C3C" BorderThickness="1">
          <DockPanel>
            <ComboBox x:Name="Bots" DockPanel.Dock="Top" Margin="0,0,0,8" Background="#3C3C3C" Foreground="#FFFFFF" BorderBrush="#555555"/>
            <Button x:Name="Send" DockPanel.Dock="Right" Content="Send" Width="72" Height="32" Margin="8,0,0,0"
                    Background="#0E639C" Foreground="#FFFFFF" BorderThickness="0" FontWeight="SemiBold"/>
            <TextBox x:Name="Prompt" Background="#2A2A2A" Foreground="#FFFFFF" BorderThickness="0"
                     VerticalContentAlignment="Center" FontSize="14" Padding="8,6"/>
          </DockPanel>
        </Border>
        <TextBox x:Name="Chat" IsReadOnly="True" Background="#181818" Foreground="#D4D4D4" BorderThickness="0"
                 TextWrapping="Wrap" VerticalScrollBarVisibility="Auto" FontSize="14"
                 Text="Ask about the open folder."/>
      </DockPanel>
    </Border>
  </Grid>
  <Border Grid.Row="2" Background="#141414" Padding="16,0">
    <TextBlock x:Name="Status" Text="Ready" Foreground="#9A9A9A" VerticalAlignment="Center" FontSize="12"/>
  </Border>
</Grid>
"""

DIALOG = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Ovanllama" Width="460" Height="320" WindowStartupLocation="CenterOwner"
        Background="#1E1E1E" Foreground="#E8E8E8" ResizeMode="NoResize">
  <StackPanel Margin="16">
    <TextBlock x:Name="Heading" FontSize="16" Margin="0,0,0,12" Foreground="#F2F2F2"/>
    <TextBlock Text="Name" Foreground="#BBBBBB" Margin="0,0,0,4"/>
    <TextBox x:Name="NameBox" Background="#2A2A2A" Foreground="#FFFFFF" Padding="8,6" Margin="0,0,0,10"/>
    <TextBlock x:Name="BodyLabel" Text="Instructions" Foreground="#BBBBBB" Margin="0,0,0,4"/>
    <TextBox x:Name="BodyBox" Background="#2A2A2A" Foreground="#FFFFFF" Padding="8,6" Height="110"
             AcceptsReturn="True" TextWrapping="Wrap" VerticalScrollBarVisibility="Auto"/>
    <Button x:Name="SaveBtn" Content="Save" HorizontalAlignment="Right" Margin="0,14,0,0" Padding="16,6" Background="#0E639C" Foreground="#FFFFFF"/>
  </StackPanel>
</Window>
"""


class MainWindow(Window):
    def __init__(self) -> None:
        Window.__init__(self)
        self.Title = "Ovanllama"
        self.Width = 1440
        self.Height = 900
        self.MinWidth = 1100
        self.MinHeight = 700
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.Background = self._brush("#141414")
        self.FontFamily = self._font("Segoe UI")
        self.current_path = ""
        self.bot_id = ""
        self.simple = True
        self._find_at = 0
        self._bot_ids: list[str] = []
        self._project_paths: list[str] = []
        self._bot_rows: list[str] = []
        self._routine_rows: list[dict[str, str]] = []
        self._changes: list[dict[str, str]] = []
        self._proposed_command = ""
        self._suggestion = ""
        self._painting = False
        self._filling = False
        self._dirty = False
        self._complete_token = 0
        self._last_terminal = ""
        self._reply_text = ""
        root = XamlReader.Parse(XAML)
        self.Content = root
        self.files = root.FindName("Files")
        self.editor = root.FindName("Editor")
        self.chat = root.FindName("Chat")
        self.prompt = root.FindName("Prompt")
        self.bots = root.FindName("Bots")
        self.file_title = root.FindName("FileTitle")
        self.status = root.FindName("Status")
        self.files_pane = root.FindName("FilesPane")
        self.projects_pane = root.FindName("ProjectsPane")
        self.bots_pane = root.FindName("BotsPane")
        self.project_list = root.FindName("ProjectList")
        self.mcp_list = root.FindName("McpList")
        self.bot_list = root.FindName("BotList")
        self.routine_list = root.FindName("RoutineList")
        self.bot_hint = root.FindName("BotHint")
        self.routine_hint = root.FindName("RoutineHint")
        self.changes_pane = root.FindName("ChangesPane")
        self.terminal_pane = root.FindName("TerminalPane")
        self.change_list = root.FindName("ChangeList")
        self.change_hint = root.FindName("ChangeHint")
        self.diff_old = root.FindName("DiffOld")
        self.diff_new = root.FindName("DiffNew")
        self.term_out = root.FindName("TermOut")
        self.term_input = root.FindName("TermInput")
        self.run_proposed = root.FindName("RunProposed")
        self.suggest_bar = root.FindName("SuggestBar")
        self.suggest_text = root.FindName("SuggestText")
        root.FindName("OpenFolder").Click += self._open_folder
        root.FindName("SaveFile").Click += self._save
        root.FindName("FormatFile").Click += self._format
        root.FindName("Explain").Click += self._explain
        root.FindName("FixFile").Click += self._fix
        self.editor.LostFocus += self._on_editor_blur
        self.editor.TextChanged += self._on_editor_typed
        self.editor.PreviewKeyDown += self._editor_keys
        root.FindName("ExitApp").Click += lambda *_: self.Close()
        root.FindName("AboutApp").Click += self._about
        root.FindName("SimpleMode").Click += lambda *_: self._set_level(True)
        root.FindName("ProMode").Click += lambda *_: self._set_level(False)
        root.FindName("ShowTerminal").Click += lambda *_: self._show_bottom("terminal")
        root.FindName("ShowChanges").Click += lambda *_: self._show_bottom("changes")
        root.FindName("FindNext").Click += self._find_next
        root.FindName("TabFiles").Click += lambda *_: self._show_left("files")
        root.FindName("TabProjects").Click += lambda *_: self._show_left("projects")
        root.FindName("TabBots").Click += lambda *_: self._show_left("bots")
        root.FindName("NewBot").Click += self._new_bot
        root.FindName("NewRoutine").Click += self._new_routine
        root.FindName("PaneChanges").Click += lambda *_: self._show_bottom("changes")
        root.FindName("PaneTerminal").Click += lambda *_: self._show_bottom("terminal")
        root.FindName("AcceptChange").Click += self._accept_change
        root.FindName("RejectChange").Click += self._reject_change
        root.FindName("AcceptAll").Click += self._accept_all
        root.FindName("RejectAll").Click += self._reject_all
        root.FindName("RunCommand").Click += self._run_typed
        root.FindName("RunProposed").Click += self._run_proposed
        root.FindName("AcceptSuggest").Click += lambda *_: self._accept_suggestion()
        root.FindName("SetupAll").Click += self._setup_all
        root.FindName("SetupOllama").Click += self._setup_ollama
        root.FindName("SetupChat").Click += lambda *_: self._pull_model("qwen3:8b")
        root.FindName("SetupFim").Click += lambda *_: self._pull_model("qwen2.5-coder:1.5b-base")
        self._setup_busy = False
        self.setup_bar = root.FindName("SetupBar")
        self.setup_text = root.FindName("SetupText")
        self.find_bar = root.FindName("FindBar")
        self.find_box = root.FindName("FindBox")
        self.welcome = root.FindName("Welcome")
        self.simple_item = root.FindName("SimpleMode")
        self.pro_item = root.FindName("ProMode")
        self.find_box.KeyDown += self._find_key
        self.PreviewKeyDown += self._keys
        root.FindName("Send").Click += self._send
        self.files.SelectedItemChanged += self._selected
        self.prompt.KeyDown += self._prompt_key
        self.term_input.KeyDown += self._term_key
        self.bots.SelectionChanged += self._bot_changed
        self.project_list.SelectionChanged += self._project_picked
        self.bot_list.SelectionChanged += self._bot_list_picked
        self.routine_list.SelectionChanged += self._routine_picked
        self.change_list.SelectionChanged += self._change_picked
        self._complete_timer = DispatcherTimer()
        self._complete_timer.Interval = TimeSpan.FromMilliseconds(450)
        self._complete_timer.Tick += self._complete_tick
        self.Loaded += self._on_load
        self.Closing += self._on_closing
        self.SourceInitialized += self._dark_title

    def _brush(self, hex_color: str):
        from System.Windows.Media import BrushConverter

        return BrushConverter().ConvertFrom(hex_color)

    def _font(self, name: str):
        from System.Windows.Media import FontFamily

        return FontFamily(name)

    def _dark_title(self, *_args) -> None:
        try:
            import ctypes
            from ctypes import byref, c_int, sizeof

            hwnd = WindowInteropHelper(self).Handle
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                int(hwnd), 20, byref(c_int(1)), sizeof(c_int)
            )
        except Exception:
            pass

    def _on_load(self, *_args) -> None:
        self.WindowState = WindowState.Maximized
        from ovanllama.preferences import load_preferences

        self._set_level(load_preferences().get("experience_tier") != "pro", persist=False)
        self._fill_bots()
        self._fill_projects()
        folder = current_root()
        if folder is not None:
            self._show_folder(folder)
        self._refresh_setup()
        if self.setup_bar.Visibility == Visibility.Visible:
            self._setup_all()
        else:
            self._set_status("Ready")

    def _set_status(self, text: str) -> None:
        self.status.Text = text

    def _mark_title(self) -> None:
        if not self.current_path:
            self.file_title.Text = "No file open"
            return
        self.file_title.Text = f"{self.current_path} *" if self._dirty else self.current_path

    def _confirm_discard(self) -> bool:
        if not self._dirty or not self.current_path:
            return True
        from System.Windows import MessageBox, MessageBoxButton, MessageBoxImage, MessageBoxResult

        result = MessageBox.Show(
            f"Save changes to {self.current_path}?",
            "Ovanllama",
            MessageBoxButton.YesNoCancel,
            MessageBoxImage.Question,
        )
        if result == MessageBoxResult.Cancel:
            return False
        if result == MessageBoxResult.Yes:
            self._save()
            return not self._dirty
        self._dirty = False
        return True

    def _on_closing(self, _sender, event) -> None:
        if not self._confirm_discard():
            event.Cancel = True

    def _ollama_ready(self) -> bool:
        try:
            with httpx.Client(timeout=1.5) as client:
                response = client.get(f"{ollama_base_url()}/api/tags")
                return response.status_code < 400
        except Exception:
            return False

    def _chat_models(self) -> list[str]:
        try:
            with httpx.Client(timeout=2) as client:
                names = [
                    str(item.get("name") or "")
                    for item in (client.get(f"{ollama_base_url()}/api/tags").json().get("models") or [])
                ]
        except Exception:
            return []
        fim = set(FIM_MODELS) | {f"{name}:latest" for name in FIM_MODELS}
        return [name for name in names if name and name not in fim]

    def _refresh_setup(self) -> None:
        if not self._ollama_ready():
            self._setup_ollama()
        missing_chat = not self._chat_models()
        missing_fim = not installed_fim_model()
        if self._ollama_ready() and not missing_chat and not missing_fim:
            self.setup_bar.Visibility = Visibility.Collapsed
            return
        self.setup_bar.Visibility = Visibility.Visible
        if not self._ollama_ready():
            self.setup_text.Text = "Ovanllama will install and start the local LLM runtime, then download the models."
        elif missing_chat or missing_fim:
            self.setup_text.Text = "Ovanllama is downloading the local models. Leave this window open."
        else:
            self.setup_text.Text = "Local AI is ready."

    def _setup_all(self, *_args) -> None:
        if self._setup_busy:
            return
        self._setup_busy = True
        self.setup_bar.Visibility = Visibility.Visible
        self.setup_text.Text = "Setting up the local LLM…"
        threading.Thread(target=self._setup_all_worker, daemon=True).start()

    def _setup_all_worker(self) -> None:
        def progress(event: dict) -> None:
            status = str(event.get("status") or "")
            if status == "downloading" and event.get("total"):
                done = int(event.get("completed") or 0) / (1024 * 1024)
                total = int(event["total"]) / (1024 * 1024)
                text = f"Downloading the Ollama installer… {done:.0f} / {total:.0f} MB"
            elif status == "launching":
                text = "Approve the Ollama installer window."
            elif status == "waiting":
                text = "Waiting for the Ollama installer to finish."
            elif event.get("error"):
                text = str(event["error"])
            else:
                text = str(event.get("message") or status or "Setting up the local LLM…")
            self.Dispatcher.BeginInvoke(Action(lambda value=text: self._setup_note(value)))

        try:
            if ollama_executable() is None:
                result = ensure_ollama(progress)
                if result.get("status") == "error":
                    return
            if not self._ollama_ready():
                self._setup_ollama()
                for _ in range(30):
                    if self._ollama_ready():
                        break
                    threading.Event().wait(0.5)
            if not self._ollama_ready():
                self.Dispatcher.BeginInvoke(Action(lambda: self._setup_note("Ollama did not start.")))
                return
            for name in ("qwen3:8b", "qwen2.5-coder:1.5b-base"):
                if name == "qwen3:8b" and self._chat_models():
                    continue
                if name != "qwen3:8b" and installed_fim_model():
                    continue
                self.Dispatcher.BeginInvoke(Action(lambda model=name: self._setup_note(f"Downloading {model}…")))
                self._pull_worker(name)
        finally:
            self._setup_busy = False
            self.Dispatcher.BeginInvoke(Action(self._refresh_setup))

    def _setup_note(self, text: str) -> None:
        self.setup_bar.Visibility = Visibility.Visible
        self.setup_text.Text = text
        self._set_status(text)

    def _setup_ollama(self, *_args) -> None:
        if self._ollama_ready():
            self._refresh_setup()
            return
        exe = ollama_executable()
        if exe is None:
            self.setup_bar.Visibility = Visibility.Visible
            self.setup_text.Text = "Install Ollama from https://ollama.com/download, then press Start Ollama."
            return
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            subprocess.Popen([str(exe), "serve"], creationflags=flags)  # noqa: S603
        except OSError as exc:
            self._set_status(f"Could not start Ollama. {exc}")
            return
        self._set_status("Starting Ollama…")
        threading.Thread(target=self._wait_for_ollama, daemon=True).start()

    def _wait_for_ollama(self) -> None:
        for _ in range(20):
            if self._ollama_ready():
                self.Dispatcher.BeginInvoke(Action(self._refresh_setup))
                return
            threading.Event().wait(0.5)
        self.Dispatcher.BeginInvoke(Action(lambda: self._set_status("Ollama did not start.")))

    def _pull_model(self, name: str) -> None:
        self._set_status(f"Downloading {name}…")
        threading.Thread(target=self._pull_worker, args=(name,), daemon=True).start()

    def _pull_worker(self, name: str) -> None:
        try:
            with httpx.Client(timeout=None) as client:
                with client.stream(
                    "POST",
                    f"{ollama_base_url()}/api/pull",
                    json={"name": name, "stream": True},
                ) as response:
                    if response.status_code >= 400:
                        raise RuntimeError(response.read().decode("utf-8", errors="replace"))
                    for line in response.iter_lines():
                        if not line:
                            continue
                        try:
                            payload = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        status = str(payload.get("status") or "")
                        if status:
                            self.Dispatcher.BeginInvoke(Action(lambda text=status: self._set_status(text)))
        except Exception as exc:  # noqa: BLE001
            self.Dispatcher.BeginInvoke(Action(lambda: self._set_status(f"Download failed. {exc}")))
            return
        self.Dispatcher.BeginInvoke(Action(self._refresh_setup))
        self.Dispatcher.BeginInvoke(Action(lambda: self._set_status(f"Ready. {name} is installed.")))

    def _show_left(self, which: str) -> None:
        self.files_pane.Visibility = Visibility.Visible if which == "files" else Visibility.Collapsed
        self.projects_pane.Visibility = Visibility.Visible if which == "projects" else Visibility.Collapsed
        self.bots_pane.Visibility = Visibility.Visible if which == "bots" else Visibility.Collapsed
        if which == "projects":
            self._fill_projects()
        if which == "bots":
            self._fill_bot_lists()

    def _show_bottom(self, which: str) -> None:
        self.changes_pane.Visibility = Visibility.Visible if which == "changes" else Visibility.Collapsed
        self.terminal_pane.Visibility = Visibility.Visible if which == "terminal" else Visibility.Collapsed

    def _set_level(self, simple: bool, persist: bool = True) -> None:
        self.simple = simple
        self.simple_item.IsChecked = simple
        self.pro_item.IsChecked = not simple
        self.find_bar.Visibility = Visibility.Collapsed if simple else Visibility.Visible
        self.welcome.Text = (
            "Start here.\n\n1. Open a folder from File.\n2. Click a file. The colors name what each word is.\n3. Press Explain this file. The agent teaches it before any code."
            if simple
            else "Ctrl+O open   Ctrl+S save   Ctrl+F find   Ctrl+E explain   Ctrl+` terminal   Tab accepts a suggestion."
        )
        if persist:
            from ovanllama.preferences import save_preferences

            save_preferences({"experience_tier": "simple" if simple else "pro"})
        self._set_status("Simple. The agent explains before it writes code." if simple else "Pro. Shortcuts are on.")

    def _keys(self, _sender, event) -> None:
        if event.Key == Key.Oem3 and event.KeyboardDevice.Modifiers == ModifierKeys.Control:
            self._show_bottom("terminal")
            self.term_input.Focus()
            event.Handled = True
            return
        if event.KeyboardDevice.Modifiers != ModifierKeys.Control:
            return
        if event.Key == Key.S:
            self._save()
            event.Handled = True
        elif event.Key == Key.O:
            self._open_folder()
            event.Handled = True
        elif event.Key == Key.F:
            self.find_bar.Visibility = Visibility.Visible
            self.find_box.Focus()
            event.Handled = True
        elif event.Key == Key.E:
            self._explain()
            event.Handled = True

    def _editor_keys(self, _sender, event) -> None:
        if event.Key == Key.Tab and self._suggestion:
            self._accept_suggestion()
            event.Handled = True
        elif event.Key == Key.Escape and self._suggestion:
            self._clear_suggestion()
            event.Handled = True

    def _find_key(self, _sender, event) -> None:
        if event.Key == Key.Enter:
            self._find_next()

    def _find_next(self, *_args) -> None:
        needle = (self.find_box.Text or "").strip()
        if not needle:
            return
        haystack = self._editor_text()
        found = haystack.lower().find(needle.lower(), self._find_at)
        if found < 0:
            found = haystack.lower().find(needle.lower())
        if found < 0:
            self._set_status(f"“{needle}” is not in this file.")
            return
        self._find_at = found + len(needle)
        line = haystack[:found].count("\n") + 1
        self._set_status(f"Found “{needle}” on line {line}.")

    def _about(self, *_args) -> None:
        from System.Windows import MessageBox

        MessageBox.Show("Ovanllama\nLocal models on this PC.", "About Ovanllama")

    def _fill_bots(self) -> None:
        self._filling = True
        self.bots.Items.Clear()
        self._bot_ids = [""]
        self.bots.Items.Add("No bot")
        for bot in list_bots():
            self.bots.Items.Add(bot["name"])
            self._bot_ids.append(bot["id"])
        self.bots.SelectedIndex = 0
        self._filling = False
        self._fill_bot_lists()

    def _fill_bot_lists(self) -> None:
        self._filling = True
        self.bot_list.Items.Clear()
        self._bot_rows = []
        for bot in list_bots():
            self.bot_list.Items.Add(bot["name"])
            self._bot_rows.append(bot["id"])
        self.bot_hint.Visibility = Visibility.Collapsed if self._bot_rows else Visibility.Visible
        self._filling = False
        self._fill_routines()

    def _fill_routines(self) -> None:
        self._filling = True
        self.routine_list.Items.Clear()
        self._routine_rows = []
        bot = find_bot(self.bot_id) if self.bot_id else None
        if bot:
            for routine in bot.get("routines") or []:
                self.routine_list.Items.Add(f"{bot['name']}: {routine['name']}")
                self._routine_rows.append({"prompt": routine["prompt"], "bot_id": bot["id"]})
        for routine in list_routines(current_root()):
            self.routine_list.Items.Add(f"Folder: {routine['name']}")
            self._routine_rows.append({"prompt": routine["prompt"], "bot_id": routine.get("bot_id") or ""})
        self.routine_hint.Visibility = Visibility.Collapsed if self._routine_rows else Visibility.Visible
        self._filling = False

    def _fill_projects(self) -> None:
        self._filling = True
        self.project_list.Items.Clear()
        self._project_paths = []
        folder = current_root()
        if folder is not None:
            remember_project(folder)
        for item in list_projects():
            label = item["name"]
            if folder is not None and Path(item["path"]).resolve() == folder.resolve():
                label = f"{label}  · open"
            self.project_list.Items.Add(label)
            self._project_paths.append(item["path"])
        servers = project_servers(folder)
        if servers:
            self.mcp_list.Text = "MCP for this folder:\n" + "\n".join(
                f"{item['name']}  {item['target']}" for item in servers
            )
        else:
            self.mcp_list.Text = "No MCP servers in this folder."
        self._filling = False

    def _bot_changed(self, *_args) -> None:
        if self._filling:
            return
        index = self.bots.SelectedIndex
        self.bot_id = self._bot_ids[index] if 0 <= index < len(self._bot_ids) else ""
        self._fill_routines()

    def _bot_list_picked(self, *_args) -> None:
        if self._filling:
            return
        index = self.bot_list.SelectedIndex
        if index < 0 or index >= len(self._bot_rows):
            return
        self.bot_id = self._bot_rows[index]
        if self.bot_id in self._bot_ids:
            self.bots.SelectedIndex = self._bot_ids.index(self.bot_id)
        self._fill_routines()

    def _project_picked(self, *_args) -> None:
        if self._filling:
            return
        index = self.project_list.SelectedIndex
        if index < 0 or index >= len(self._project_paths):
            return
        if not self._confirm_discard():
            self._fill_projects()
            return
        try:
            folder = set_root(self._project_paths[index])
        except ValueError as exc:
            self._set_status(str(exc))
            return
        self._show_folder(folder)
        self._show_left("files")

    def _routine_picked(self, *_args) -> None:
        if self._filling:
            return
        index = self.routine_list.SelectedIndex
        if index < 0 or index >= len(self._routine_rows):
            return
        row = self._routine_rows[index]
        if row.get("bot_id") and row["bot_id"] in self._bot_ids:
            self.bots.SelectedIndex = self._bot_ids.index(row["bot_id"])
            self.bot_id = row["bot_id"]
        self.prompt.Text = row["prompt"]
        self._send()

    def _new_bot(self, *_args) -> None:
        values = self._ask("New bot", "Instructions")
        if not values:
            return
        try:
            save_bot(values["name"], values["body"], "code_server_repo")
        except ValueError as exc:
            self._set_status(str(exc))
            return
        self._fill_bots()
        self._set_status(f"Saved bot {values['name']}.")

    def _new_routine(self, *_args) -> None:
        values = self._ask("New routine", "What should it do?")
        if not values:
            return
        try:
            if self.bot_id:
                save_bot_routine(self.bot_id, values["name"], values["body"], "code_server_repo")
            else:
                folder = current_root()
                if folder is None:
                    raise ValueError("Open a folder, or pick a bot, before saving a routine.")
                save_routine(folder, values["name"], values["body"], "code_server_repo")
        except ValueError as exc:
            self._set_status(str(exc))
            return
        self._fill_routines()
        self._set_status(f"Saved routine {values['name']}.")

    def _ask(self, heading: str, body_label: str) -> dict[str, str] | None:
        dialog = XamlReader.Parse(DIALOG)
        dialog.Owner = self
        dialog.FindName("Heading").Text = heading
        dialog.FindName("BodyLabel").Text = body_label
        saved = {"ok": False}

        def accept(*_args) -> None:
            saved["ok"] = True
            dialog.Close()

        dialog.FindName("SaveBtn").Click += accept
        dialog.ShowDialog()
        if not saved["ok"]:
            return None
        name = (dialog.FindName("NameBox").Text or "").strip()
        body = (dialog.FindName("BodyBox").Text or "").strip()
        if not name or not body:
            self._set_status("Name and instructions are both needed.")
            return None
        return {"name": name, "body": body}

    def _open_folder(self, *_args) -> None:
        if not self._confirm_discard():
            return
        dialog = FolderBrowserDialog()
        dialog.Description = "Open a project folder"
        if dialog.ShowDialog() != DialogResult.OK:
            return
        self._show_folder(set_root(dialog.SelectedPath))

    def _show_folder(self, folder) -> None:
        remember_project(folder)
        self.files.Items.Clear()
        self.current_path = ""
        self._dirty = False
        self._set_editor_text("")
        self.file_title.Text = "No file open"
        self.welcome.Visibility = Visibility.Visible
        data = list_dir("")
        for entry in data["dirs"]:
            self.files.Items.Add(self._dir_item(entry["name"], entry["path"]))
        for entry in data["files"]:
            self.files.Items.Add(self._file_item(entry["name"], entry["path"]))
        self.Title = f"Ovanllama — {folder.name}"
        self._fill_projects()
        self._fill_routines()
        self._set_status(folder.name)

    def _dir_item(self, name: str, path: str) -> TreeViewItem:
        item = TreeViewItem()
        item.Header = name
        item.Tag = path
        item.Uid = "dir"
        item.Items.Add(self._placeholder())
        item.Expanded += self._expanded
        return item

    def _file_item(self, name: str, path: str) -> TreeViewItem:
        item = TreeViewItem()
        item.Header = name
        item.Tag = path
        item.Uid = "file"
        return item

    def _placeholder(self) -> TreeViewItem:
        item = TreeViewItem()
        item.Header = "…"
        item.Uid = "placeholder"
        return item

    def _expanded(self, sender, event) -> None:
        item = sender
        if item.Uid != "dir" or item.Items.Count != 1:
            return
        first = item.Items[0]
        if first.Uid != "placeholder":
            return
        item.Items.Clear()
        data = list_dir(str(item.Tag))
        for entry in data["dirs"]:
            item.Items.Add(self._dir_item(entry["name"], entry["path"]))
        for entry in data["files"]:
            item.Items.Add(self._file_item(entry["name"], entry["path"]))

    def _selected(self, *_args) -> None:
        item = self.files.SelectedItem
        if item is None or item.Uid != "file":
            return
        path = str(item.Tag)
        if path == self.current_path:
            return
        if not self._confirm_discard():
            return
        try:
            data = read_file(path)
        except ValueError as exc:
            self._set_status(str(exc))
            return
        self.current_path = data["path"]
        self._dirty = False
        self._set_editor_text(data["content"])
        self._paint()
        self._mark_title()
        self.welcome.Visibility = Visibility.Collapsed
        problem = self._report_error()
        self._set_status(problem or self.current_path)

    def _editor_text(self) -> str:
        document = self.editor.Document
        raw = TextRange(document.ContentStart, document.ContentEnd).Text
        if raw.endswith("\r\n"):
            raw = raw[:-2]
        return raw.replace("\r\n", "\n")

    def _set_editor_text(self, text: str) -> None:
        from System.Windows import Thickness

        self._painting = True
        document = FlowDocument()
        paragraph = Paragraph()
        paragraph.Margin = Thickness(0)
        if text:
            paragraph.Inlines.Add(Run(text))
        document.Blocks.Add(paragraph)
        self.editor.Document = document
        self._painting = False

    def _paint(self) -> None:
        from System.Windows import Thickness

        text = self._editor_text()
        spans = tokens(text, language_for(self.current_path))
        colors = {
            "action": "#569CD6",
            "text": "#CE9178",
            "note": "#6A9955",
            "number": "#B5CEA8",
            "plain": "#D4D4D4",
        }
        self._painting = True
        document = FlowDocument()
        paragraph = Paragraph()
        paragraph.Margin = Thickness(0)
        cursor = 0
        for start, end, kind in spans + [(len(text), len(text), "plain")]:
            if start > cursor:
                run = Run(text[cursor:start])
                run.Foreground = BrushConverter().ConvertFrom(colors["plain"])
                paragraph.Inlines.Add(run)
            if end > start:
                run = Run(text[start:end])
                run.Foreground = BrushConverter().ConvertFrom(colors.get(kind, colors["plain"]))
                paragraph.Inlines.Add(run)
            cursor = max(cursor, end)
        document.Blocks.Add(paragraph)
        self.editor.Document = document
        self._painting = False

    def _caret_offset(self) -> int:
        try:
            raw = TextRange(self.editor.Document.ContentStart, self.editor.CaretPosition).Text or ""
            return len(raw.replace("\r\n", "\n"))
        except Exception:
            return len(self._editor_text())

    def _on_editor_typed(self, *_args) -> None:
        if self._painting or not self.current_path:
            return
        self._dirty = True
        self._mark_title()
        self._clear_suggestion()
        self._complete_timer.Stop()
        self._complete_timer.Start()

    def _complete_tick(self, *_args) -> None:
        self._complete_timer.Stop()
        if not self.current_path:
            return
        text = self._editor_text()
        offset = max(0, min(self._caret_offset(), len(text)))
        prefix = text[:offset]
        suffix = text[offset:]
        if len(prefix.strip()) < 2:
            return
        self._complete_token += 1
        token = self._complete_token
        threading.Thread(target=self._complete_worker, args=(prefix, suffix, token), daemon=True).start()

    def _complete_worker(self, prefix: str, suffix: str, token: int) -> None:
        result = complete(prefix, suffix)
        suggestion = result.get("text") or ""
        if not suggestion:
            return

        def show() -> None:
            if token != self._complete_token:
                return
            self._suggestion = suggestion
            if self.simple:
                self.suggest_text.Text = explain(suggestion)
            else:
                self.suggest_text.Text = suggestion.replace("\n", "  ")
            self.suggest_bar.Visibility = Visibility.Visible

        self.Dispatcher.BeginInvoke(Action(show))

    def _accept_suggestion(self) -> None:
        if not self._suggestion:
            return
        try:
            self.editor.CaretPosition.InsertTextInRun(self._suggestion)
        except Exception:
            text = self._editor_text()
            offset = self._caret_offset()
            self._set_editor_text(text[:offset] + self._suggestion + text[offset:])
        self._clear_suggestion()
        self._dirty = True
        self._mark_title()
        self._set_status("Suggestion inserted.")

    def _clear_suggestion(self) -> None:
        self._suggestion = ""
        self.suggest_bar.Visibility = Visibility.Collapsed

    def _report_error(self) -> str:
        if not self.current_path:
            return ""
        return find_error(self._editor_text(), language_for(self.current_path))

    def _on_editor_blur(self, *_args) -> None:
        self._paint()
        problem = self._report_error()
        if problem:
            self._set_status(problem)

    def _format(self, *_args) -> None:
        if not self.current_path:
            self._set_status("Open a file first.")
            return
        text = format_code(self._editor_text(), language_for(self.current_path))
        self._set_editor_text(text)
        self._paint()
        self._dirty = True
        self._mark_title()
        problem = self._report_error()
        self._set_status(problem or "Formatted. Blue is an action, orange is quoted text, green is a note.")

    def _explain(self, *_args) -> None:
        if not self.current_path:
            self._set_status("Open a file first.")
            return
        self.prompt.Text = (
            "Teach me this file in plain language. "
            "Blue words are actions, orange words are text in quotes, "
            "green words are notes, and pale words are numbers. "
            "Tell me what it does before you show any code.\n\n"
            + self._editor_text()[:5000]
        )
        self._send()

    def _fix(self, *_args) -> None:
        if not self.current_path:
            self._set_status("Open a file first.")
            return
        problem = self._report_error() or "Look for the bug in this file."
        terminal = self._last_terminal or "(no terminal output yet)"
        self.prompt.Text = (
            "Fix this. Propose a change I can accept, and a command if you need to run the project.\n"
            f"{problem}\nLast terminal output:\n{terminal}\n\n"
            + self._editor_text()[:5000]
        )
        self._send()

    def _save(self, *_args) -> None:
        if not self.current_path:
            self._set_status("Open a file first.")
            return
        try:
            text = self._editor_text()
            write_file(self.current_path, text)
        except ValueError as exc:
            self._set_status(str(exc))
            return
        self._dirty = False
        self._mark_title()
        problem = self._report_error()
        self._set_status(problem or f"Saved {self.current_path}")

    def _prompt_key(self, _sender, event) -> None:
        if event.Key == Key.Enter:
            self._send()

    def _term_key(self, _sender, event) -> None:
        if event.Key == Key.Enter:
            self._run_typed()

    def _send(self, *_args) -> None:
        text = (self.prompt.Text or "").strip()
        if not text:
            return
        self.prompt.Text = ""
        self._append(f"\nYou\n{text}\n\n")
        snapshot = {
            "path": self.current_path,
            "text": self._editor_text() if self.current_path else "",
            "simple": self.simple,
            "bot_id": self.bot_id,
            "terminal": self._last_terminal,
        }
        threading.Thread(target=self._reply, args=(text, snapshot), daemon=True).start()

    def _chat_model(self) -> str:
        preferred = env_value("DEFAULT_MODEL", "qwen3:8b")
        try:
            with httpx.Client(timeout=3) as client:
                names = {
                    str(item.get("name") or "")
                    for item in (client.get(f"{ollama_base_url()}/api/tags").json().get("models") or [])
                }
        except Exception:
            return "qwen3:8b"
        fim = set(FIM_MODELS) | {f"{name}:latest" for name in FIM_MODELS}
        for candidate in ("qwen3:8b", preferred):
            if candidate in names and candidate not in fim:
                return candidate
        for name in names:
            if name not in fim:
                return name
        return "qwen3:8b"

    def _reply(self, text: str, snapshot: dict[str, str] | None = None) -> None:
        snap = snapshot or {}
        path = str(snap.get("path") or "")
        open_text = str(snap.get("text") or "")
        simple = bool(snap.get("simple", self.simple))
        bot_id = str(snap.get("bot_id") or self.bot_id)
        terminal = str(snap.get("terminal") or "")
        messages = []
        bot = find_bot(bot_id) if bot_id else None
        if bot:
            messages.append({"role": "system", "content": f"You are {bot['name']}.\n{bot['instructions']}"})
        folder = current_root()
        if folder is not None:
            messages.append({"role": "system", "content": f"The open folder is {folder}."})
            context = project_context(file=path, query=text)
            if context:
                messages.append({"role": "system", "content": context})
        messages.append({"role": "system", "content": instruction()})
        if terminal:
            messages.append({"role": "system", "content": "Last terminal output:\n" + terminal[-4000:]})
        messages.append(
            {
                "role": "system",
                "content": (
                    "The person is learning, not only generating code. "
                    "Explain in plain language before any code. "
                    "Blue words are actions, orange words are text in quotes, "
                    "green words are notes, and pale words are numbers."
                    if simple
                    else "The person is an experienced developer. Be concise, name the file and line, and show the change."
                ),
            }
        )
        if path:
            messages.append(
                {
                    "role": "system",
                    "content": f"Open file {path}:\n{open_text[:5000]}",
                }
            )
        messages.append({"role": "user", "content": text})
        self._append("Ovanllama\n")
        collected: list[str] = []
        try:
            with httpx.Client(timeout=None) as client:
                with client.stream(
                    "POST",
                    f"{ollama_base_url()}/api/chat",
                    json={"model": self._chat_model(), "messages": messages, "stream": True, "think": False},
                ) as response:
                    if response.status_code >= 400:
                        self._append(response.read().decode("utf-8", errors="replace") + "\n")
                        return
                    for line in response.iter_lines():
                        if not line:
                            continue
                        try:
                            payload = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if payload.get("error"):
                            self._append(str(payload["error"]) + "\n")
                            return
                        piece = ((payload.get("message") or {}).get("content")) or ""
                        if piece:
                            collected.append(piece)
                            self._append(piece)
        except Exception as exc:  # noqa: BLE001
            self._append(f"\nOllama isn't available. {exc}\n")
        self._append("\n")
        self._offer_reply("".join(collected), text, path)

    def _offer_reply(self, reply: str, user_text: str, open_file: str = "") -> None:
        if not self.Dispatcher.CheckAccess():
            self.Dispatcher.BeginInvoke(Action(lambda: self._offer_reply(reply, user_text, open_file)))
            return
        lowered = user_text.lower()
        allow_full = any(word in lowered for word in ("fix", "change", "write", "update", "replace", "implement"))
        parsed = parse_reply(reply, open_file or self.current_path, allow_full_file=allow_full)
        self._changes = parsed["changes"]
        self._proposed_command = parsed["commands"][0] if parsed["commands"] else ""
        self.run_proposed.Visibility = Visibility.Visible if self._proposed_command else Visibility.Collapsed
        if self._changes:
            self._fill_changes()
            self._show_bottom("changes")
            self._set_status("A change is ready. Accept writes it. Reject leaves the file alone.")
        elif self._proposed_command:
            self._show_bottom("terminal")
            self._set_status(f"Proposed command: {self._proposed_command}")

    def _fill_changes(self) -> None:
        self._filling = True
        self.change_list.Items.Clear()
        for change in self._changes:
            self.change_list.Items.Add(change["path"])
        self._filling = False
        self.change_hint.Visibility = Visibility.Collapsed if self._changes else Visibility.Visible
        if self._changes:
            self.change_list.SelectedIndex = 0
            self._show_change(0)
        else:
            self.diff_old.Text = ""
            self.diff_new.Text = ""

    def _change_picked(self, *_args) -> None:
        if self._filling:
            return
        self._show_change(self.change_list.SelectedIndex)

    def _show_change(self, index: int) -> None:
        if index < 0 or index >= len(self._changes):
            self.diff_old.Text = ""
            self.diff_new.Text = ""
            return
        shown = preview(self._changes[index])
        if shown["error"]:
            self.diff_old.Text = shown["error"]
            self.diff_new.Text = shown["new"]
            return
        rows = review_rows(shown["old"], shown["new"])
        self.diff_old.Text = "\n".join(row["old"] for row in rows)
        self.diff_new.Text = "\n".join(row["new"] for row in rows)

    def _accept_change(self, *_args) -> None:
        index = self.change_list.SelectedIndex
        if index < 0 or index >= len(self._changes):
            return
        change = self._changes[index]
        try:
            apply_change(change)
        except ValueError as exc:
            self._set_status(str(exc))
            return
        self._changes.pop(index)
        if self.current_path == change["path"]:
            try:
                data = read_file(change["path"])
                self._set_editor_text(data["content"])
                self._paint()
            except ValueError:
                pass
        self._fill_changes()
        self._set_status(f"Accepted {change['path']}")

    def _reject_change(self, *_args) -> None:
        index = self.change_list.SelectedIndex
        if index < 0 or index >= len(self._changes):
            return
        path = self._changes[index]["path"]
        self._changes.pop(index)
        self._fill_changes()
        if not self._changes:
            self._show_bottom("terminal")
        self._set_status(f"Rejected {path}")

    def _accept_all(self, *_args) -> None:
        pending = list(self._changes)
        for change in pending:
            try:
                apply_change(change)
            except ValueError as exc:
                self._set_status(str(exc))
                return
        self._changes = []
        self._fill_changes()
        if self.current_path:
            try:
                data = read_file(self.current_path)
                self._set_editor_text(data["content"])
                self._paint()
            except ValueError:
                pass
        self._set_status("Accepted every proposed change.")

    def _reject_all(self, *_args) -> None:
        self._changes = []
        self._fill_changes()
        self._show_bottom("terminal")
        self._set_status("Rejected every proposed change.")

    def _run_typed(self, *_args) -> None:
        command = (self.term_input.Text or "").strip()
        if not command:
            return
        self.term_input.Text = ""
        self._show_bottom("terminal")
        threading.Thread(target=self._run_worker, args=(command, False), daemon=True).start()

    def _run_proposed(self, *_args) -> None:
        if not self._proposed_command:
            return
        command = self._proposed_command
        self._proposed_command = ""
        self.run_proposed.Visibility = Visibility.Collapsed
        threading.Thread(target=self._run_worker, args=(command, True), daemon=True).start()

    def _run_worker(self, command: str, from_agent: bool) -> None:
        self._term_append(f"\n> {command}\n")
        try:
            result = run_command(command)
        except ValueError as exc:
            self._term_append(str(exc) + "\n")
            return
        output = result["output"] or "(no output)"
        self._last_terminal = f"$ {command}\n{output}\nexit {result['code']}"
        self._term_append(output + f"\nexit {result['code']}\n")
        if from_agent:
            self._append(f"\nTerminal\n{self._last_terminal}\n")
            if not result["ok"]:
                self.prompt.Dispatcher.BeginInvoke(
                    Action(lambda: self._queue_fix_from_terminal())
                )

    def _queue_fix_from_terminal(self) -> None:
        self.prompt.Text = (
            "The command failed. Read the terminal output and propose a change I can accept.\n\n"
            + self._last_terminal
        )

    def _term_append(self, text: str) -> None:
        if not self.Dispatcher.CheckAccess():
            self.Dispatcher.BeginInvoke(Action(lambda value=text: self._term_append(value)))
            return
        self.term_out.AppendText(text)
        self.term_out.ScrollToEnd()

    def _append(self, text: str) -> None:
        if not self.Dispatcher.CheckAccess():
            self.Dispatcher.BeginInvoke(Action(lambda value=text: self._append(value)))
            return
        self.chat.AppendText(text)
        self.chat.ScrollToEnd()


def run() -> None:
    from System.Windows import Application

    def start() -> None:
        app = Application()
        app.Run(MainWindow())

    thread = Thread(ThreadStart(start))
    thread.SetApartmentState(ApartmentState.STA)
    thread.Start()
    thread.Join()
